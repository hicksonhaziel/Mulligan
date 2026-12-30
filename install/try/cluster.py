"""Fill in the release's single-node example for this one disposable runner."""

import json
import re
import subprocess
import sys
import tomllib
from ipaddress import IPv4Address
from pathlib import Path


def interface():
    def ip(*args):
        return json.loads(subprocess.check_output(["ip", "-j", "-4", *args]))

    devices = {r["dev"] for r in ip("route", "show", "default")}
    if len(devices) != 1:
        raise SystemExit("Need a single default interface")
    dev = devices.pop()
    (card,) = ip("addr", "show", "dev", dev)
    (address,) = [x["local"] for x in card["addr_info"] if x["scope"] == "global"]
    return dev, address


def render(template, dev, address):
    ip = IPv4Address(address)
    if (
        not ip.is_private
        or ip.is_loopback
        or ip.is_reserved
        or ip.is_unspecified
        or ip.is_link_local
        or ip.is_multicast
        or not re.fullmatch(r"[\w.-]+", dev)
    ):
        raise SystemExit("Expected a private runner interface")
    spec = tomllib.loads(template)
    old = spec["cluster"]
    pool = spec["worker"][0]["storage"]["pools"]["local"]
    replacements = (
        ("version", spec["release"]["version"], "0.1.25"),
        ("ssh", old["ssh"], "trial"),
        ("outside", old["worker"]["outside"], dev),
        ("size", pool["size"], "8GiB"),
    )
    for key, value, new in replacements:
        source = f'{key} = "{value}"'
        assert template.count(source) == 1
        template = template.replace(source, f'{key} = "{new}"')
    result = template.replace(old["at"], address)
    config = tomllib.loads(result)
    assert config["cluster"]["at"] == address
    assert config["ingress"][0]["addresses"] == [address]
    assert all(r["blocks"] == [address + "/32"] for r in config["cluster"]["ranges"])
    assert config["worker"][0]["storage"]["pools"]["local"]["size"] == "8GiB"
    return result


if __name__ == "__main__":
    template = Path(sys.argv[1]).read_text()
    with Path(sys.argv[2]).open("x") as f:
        f.write(render(template, *interface()))
