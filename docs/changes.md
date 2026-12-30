# What can be put back

A difference can suggest an experiment. It cannot, on its own, explain
a failure. The [observer](../pytest-mulligan/mulligan/observe.py) records
values, changes selected ones **inside a disposable trial**, then reads
back the full set of visible differences. A change through an alias
can affect more than the requested value. An extra or missing effect
invalidates the experiment.

## What is visible

| Place | What is measured | Limits |
|---|---|---|
| Loaded Python modules under the project root | Module variables and attributes declared on plain classes | No descriptors, inherited attributes, properties, custom metaclasses or object graphs |
| Containers | Individual string keys and list indices when possible | Changes of length or key order can require the entire container |
| Context variables referenced there | Current value including an explicit default | Cannot erase a binding back to an unbound variable. Setting the default restores the read value only |
| [Process](../pytest-mulligan/mulligan/ambient.py) | Environment entries, working directory, `sys.path` | One interpreter. Directories must exist and a change of directory must stay in the tree |
| Import cache | A missing entry, a `None` entry or a package binding with its search path | Replay installs an inert package with that path. It does not import the package, execute its initializer or reconstruct module contents |
| [Selected files](../pytest-mulligan/mulligan/files.py) | Contents or absence, up to 32 relative paths, each at most 4 KiB | No directory scan, links, special files or missing parents. Only bytes are compared. Permissions, times, inode identity and open descriptors can differ |

The [value format](../pytest-mulligan/mulligan/value.py) admits exact
built-in booleans, numbers, strings, bytes, lists, tuples, sets,
string-keyed dictionaries and `None`. Absence has a distinct encoding.
Depth, element count and size are bounded. Type matters even when
Python equality would say that `True`, `1` and `1.0` are the same.

Inspection reads ordinary namespace dictionaries. It does not invoke
project-defined equality, rendering, copying, iteration or attribute
hooks to discover values. Unreadable values are recorded separately from
missing ones. Some private names are excluded. Treat the tree and the
environment as sensitive. Use only [trusted code](security.md) with a
single thread and ordinary Python runtime objects. A test that replaces
the interpreter's own functions can invalidate any observation.

The [controls](../pytest-mulligan/tests/test_observe.py) exercise changes
in both directions, opaque objects with inspection hooks, an aliased
list, a value that moved during an edit, and files that must stay closed.
