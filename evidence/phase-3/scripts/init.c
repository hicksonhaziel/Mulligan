// PID 1 for a disposable, single-disk lab VM. Never run on a host.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <linux/fs.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <termios.h>
#include <unistd.h>

#define PG "/usr/lib/postgresql/16/bin/"
static int root, disk;

static void check(int ok, const char *what)
{
    if (!ok) {
        dprintf(2, "\nCOUNTER ERROR %s errno=%d\n", what, errno);
        for (;;) pause();
    }
}

static void guard(void)
{
    struct stat fs, dev;
    uint64_t bytes = 0;
    char label[16], cmd[1024] = {0}, marker[16] = {0};
    int fd = open("/proc/cmdline", O_RDONLY);
    check(getpid() == 1 && getuid() == 0 && fd >= 0 && read(fd, cmd, 1023) > 0 &&
          strstr(cmd, "mulligan.disposable=phase3") && strstr(cmd, "root=/dev/vda "), "boot guard");
    close(fd);
    fd = open("/.mulligan-lab", O_RDONLY);
    check(fd >= 0 && read(fd, marker, 15) == 14 && !strcmp(marker,"disposable-v1\n"), "lab marker");
    close(fd);
    check(!fstat(root,&fs) && !fstat(disk,&dev) && S_ISBLK(dev.st_mode) &&
          fs.st_dev == dev.st_rdev && ioctl(disk, BLKGETSIZE64, &bytes) == 0 &&
          bytes == 384ULL * 1024 * 1024 && access("/dev/vdb", F_OK) != 0 &&
          pread(disk,label,16,1024+120) == 16 && !memcmp(label,"MULLIGAN_LAB",13), "dedicated root disk");
}

static pid_t start(char *const argv[], int user, int quiet)
{
    pid_t pid = fork();
    check(pid >= 0, "fork");
    if (pid) return pid;
    int fd = open("/dev/null",O_RDWR);
    if (fd < 0 || dup2(fd,0)<0) _exit(121);
    if (quiet && (dup2(fd,1)<0 || dup2(fd,2)<0)) _exit(122);
    if (user && (setgid(1000) || setuid(1000))) _exit(123);
    execv(argv[0],argv);
    dprintf(2,"exec failed %s errno=%d\n",argv[0],errno);
    _exit(124);
}

static int run(char *const argv[], int quiet)
{
    pid_t pid = start(argv, 0, quiet);
    int status;
    check(waitpid(pid,&status,0)==pid && WIFEXITED(status),"child exit");
    return WEXITSTATUS(status);
}

static void sql(char *command)
{
    char *args[] = {PG "psql", "-XAtq", "-v", "ON_ERROR_STOP=1", "-c", command, NULL};
    check(!run(args,0),"SQL");
}

static void verify(void)
{
    guard();
    sql("DO $$BEGIN IF EXISTS (SELECT 1 FROM turns) THEN RAISE EXCEPTION 'row survived'; END IF; END$$");
    char *args[] = {PG "pg_amcheck", "--database=postgres", NULL};
    check(!run(args,0),"pg_amcheck");
}

static void fill(void)
{
    int out = open("/fill", O_WRONLY|O_CREAT|O_EXCL, 0600);
    check(out >= 0,"fill file");
    static unsigned char data[1 << 20];
    memset(data,0x57,sizeof(data));
    uint64_t total = 0;
    for (;;) {
        ssize_t count=write(out,data,sizeof(data));
        if (count < 0 && errno == ENOSPC) break;
        check(count>0 && total < (384ULL<<20),"fill write");
        total += count;
    }
    check(total > (1ULL<<20) && !fsync(out) && !close(out),"fill sync");
    dprintf(1,"\nFILLED bytes=%llu ENOSPC\n",(unsigned long long)total);
}

// The guest kernel has no hung task detector. If an order takes longer than a
// minute, ask the kernel for the stack of every blocked task.
static pid_t watch(void)
{
    pid_t pid=fork();
    check(pid>=0,"watchdog");
    if (pid) return pid;
    sleep(60);
    int fd=open("/proc/sysrq-trigger",O_WRONLY);
    dprintf(1,"\nSLOW order, blocked tasks follow\n");
    _exit(fd<0 || write(fd,"w",1)!=1);
}

// mkfs.ext4 opens its target with O_EXCL and the kernel refuses that for a
// mounted disk. Make the new filesystem in tmpfs, then write it over the live
// root. Copy the first 64 MiB and every later MiB containing allocated data.
static void format(void)
{
    char *args[]={"/sbin/mkfs.ext4","-q","-F","-E","nodiscard,lazy_itable_init=0","-L","REPLACED","/tmp/new.ext4",NULL};
    int from=open("/tmp/new.ext4",O_RDWR|O_CREAT|O_EXCL|O_CLOEXEC,0600);
    check(from>=0 && !ftruncate(from,384LL<<20) && !run(args,0),"new filesystem");
    int to=open("/dev/vda",O_WRONLY|O_CLOEXEC);
    check(to>=0,"open live disk");
    static unsigned char data[1<<20];
    for (off_t at=0; at<384LL<<20; at+=sizeof(data)) {
        off_t next=lseek(from,at,SEEK_DATA);
        check(next>=0 || errno==ENXIO,"find filesystem data");
        // Past the first 64 MiB copy only what the new filesystem uses.
        if (at>=64<<20 && (next<0 || next>=at+(off_t)sizeof(data))) continue;
        check(pread(from,data,sizeof(data),at)==(ssize_t)sizeof(data) &&
              pwrite(to,data,sizeof(data),at)==(ssize_t)sizeof(data),"overwrite live disk");
    }
    check(!fsync(to) && !close(to) && !close(from),"sync live disk");
    static _Alignas(4096) unsigned char head[4096];
    int raw=open("/dev/vda",O_RDONLY|O_DIRECT|O_CLOEXEC);
    check(raw>=0 && pread(raw,head,sizeof(head),0)==(ssize_t)sizeof(head) &&
          !memcmp(head+1144,"REPLACED",9),"new label on the disk");
    close(raw);
}

// Leave fresh dirty pages on the actual root. Read them back on every return.
static unsigned char dirty[1<<20];
static void prepare_live(void)
{
    int fd=open("/dirty",O_CREAT|O_EXCL|O_WRONLY,0600);
    memset(dirty,0xa7,sizeof(dirty));
    check(fd>=0 && write(fd,dirty,sizeof(dirty))==sizeof(dirty) && !close(fd),"dirty root");
    FILE *fp=fopen("/proc/meminfo","r");
    char line[128];
    unsigned long kb=0;
    check(fp!=NULL,"meminfo");
    while (fgets(line,sizeof(line),fp) && sscanf(line,"Dirty: %lu",&kb)!=1) {}
    fclose(fp);
    check(kb>=1024,"no dirty pages");
    dprintf(1,"\nDISK live dirty_kib=%lu\n",kb);
}

static void check_live(void)
{
    int fd=open("/dirty",O_RDONLY);
    unsigned char buf[4096];
    check(fd>=0,"live file");
    for (size_t off=0; off<sizeof(dirty); off+=sizeof(buf))
        check(read(fd,buf,sizeof(buf))==sizeof(buf) && !memcmp(buf,dirty+off,sizeof(buf)),"dirty contents");
    check(!close(fd),"close live file");
}

// A warm Postgres buffer can hide a discarded disk map. Also check a full
// page through direct I/O on two separate opens across the unmark.
static void keep(int before)
{
    static _Alignas(4096) unsigned char page[4096], got[4096];
    memset(page,0x5b,sizeof(page));
    int flags=before ? O_CREAT|O_EXCL|O_WRONLY : O_RDONLY;
    int fd=open("/kept",flags|O_DIRECT,0600);
    check(fd>=0,"unmark file");
    if (before) {
        check(write(fd,page,sizeof(page))==sizeof(page) && !fsync(fd),"unmark write");
        sql("INSERT INTO turns VALUES (301)");
    } else {
        check(read(fd,got,sizeof(got))==sizeof(got) && !memcmp(page,got,sizeof(page)),"unmark read");
        sql("INSERT INTO turns VALUES (302)");
    }
    check(!close(fd),"unmark close");
    sql("CHECKPOINT");
    sql(before ?
        "DO $$BEGIN IF (SELECT array_agg(n) FROM turns) IS DISTINCT FROM ARRAY[301] THEN RAISE EXCEPTION 'before'; END IF; END$$" :
        "DO $$BEGIN IF (SELECT array_agg(n ORDER BY n) FROM turns) IS DISTINCT FROM ARRAY[301,302] THEN RAISE EXCEPTION 'after'; END IF; END$$");
    dprintf(1,"\nDISK %s\n",before ? "kept 301 direct=written" : "kept 301,302 direct=ok");
}

int main(void)
{
    if (getpid()!=1 || getuid()!=0) return 125;
    struct termios mode;
    check(!tcgetattr(0,&mode),"tty");
    cfmakeraw(&mode);
    check(!tcsetattr(0,TCSANOW,&mode),"raw");
    check(!mount("proc","/proc","proc",0,NULL),"proc");
    if (access("/dev/vda",F_OK)) check(!mount("devtmpfs","/dev","devtmpfs",0,NULL),"devtmpfs");
    root=open("/",O_RDONLY|O_DIRECTORY|O_CLOEXEC);
    disk=open("/dev/vda",O_RDONLY|O_CLOEXEC);
    guard();
    check(!mount("tmpfs","/tmp","tmpfs",0,"mode=1777"),"tmpfs");
    mkdir("/dev/shm",01777);
    check(!mount("tmpfs","/dev/shm","tmpfs",0,"mode=1777"),"shared memory");
    setenv("PGHOST","/tmp",1);
    setenv("PGDATABASE","postgres",1);
    setenv("PGUSER","lab",1);
    setenv("LC_ALL","C",1);
    setenv("PATH",PG ":/bin:/sbin",1);
    char *server[]={PG "postgres","-D","/db",NULL};
    pid_t child=start(server,1,0);
    // Wait for a successful SQL connection, bounded by the lab boot timeout.
    char *probe[]={PG "psql","-XAtq","-c","SELECT 1",NULL};
    while (run(probe,1)) {
        check(waitpid(child,NULL,WNOHANG)==0,"database startup");
        usleep(20000);
    }
    sql("CREATE EXTENSION amcheck; CREATE TABLE turns(n integer PRIMARY KEY);");
    sql("CHECKPOINT");
    verify();
    dprintf(1,"\nDISK ready postgres=16 root=vda\n");
    char cmd[1024]={0};
    int fd=open("/proc/cmdline",O_RDONLY);
    check(fd>=0 && read(fd,cmd,sizeof(cmd)-1)>0 && !close(fd),"boot mode");
    int live=strstr(cmd,"mulligan.unfrozen=1")!=NULL;
    int frozen=!live;
    if (live) prepare_live();
    else {
        check(!ioctl(root,FIFREEZE,0),"freeze");
        dprintf(1,"\nDISK frozen\n");
    }
    for (;;) {
        unsigned char op;
        check(read(0,&op,1)==1,"order");
        pid_t dog=watch();
        guard();
        if (frozen) check(!ioctl(root,FITHAW,0),"thaw");
        frozen=0;
        if (op=='i') {
            uint32_t n;
            unsigned char *p=(unsigned char *)&n;
            for (size_t i=0;i<sizeof(n);i++) check(read(0,p+i,1)==1,"number");
            char command[192];
            snprintf(command,sizeof(command),"INSERT INTO turns VALUES (%u)",n);
            sql(command);
            sql("CHECKPOINT");
            snprintf(command,sizeof(command),"DO $$BEGIN IF (SELECT array_agg(n) FROM turns) IS DISTINCT FROM ARRAY[%u] THEN RAISE EXCEPTION 'insert'; END IF; END$$",n);
            sql(command);
            dprintf(1,"\nDISK inserted %u checkpoint\n",n);
        } else if (op=='k' || op=='u') {
            keep(op=='k');
        } else if (op=='v') {
            if (live) check_live();
            check(access("/fill", F_OK)!=0,"full disk survived");
            verify();
            dprintf(1,"\nDISK empty amcheck=ok\n");
        } else if (op=='d') {
            char *args[]={"/bin/rm","-rf","--no-preserve-root","--one-file-system","/",NULL};
            int rc=run(args,1);
            check(rc<=1 && access("/.mulligan-lab",F_OK)!=0 && access(PG "postgres",F_OK)!=0 &&
                  access("/db/PG_VERSION",F_OK)!=0,"root removed");
            sync();
            dprintf(1,"\nDISK removed rc=%d\n",rc);
        } else if (op=='m') {
            format();
            dprintf(1,"\nDISK formatted label=REPLACED\n");
        } else if (op=='f') {
            fill();
            dprintf(1,"\nDISK full\n");
        } else check(0,"unknown operation");
        check(!kill(dog,SIGKILL) && waitpid(dog,NULL,0)==dog,"stop watchdog");
    }
}
