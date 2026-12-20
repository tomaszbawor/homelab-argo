"""Configure applications before their database is opened."""

import base64
import configparser
import hashlib
import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

app = sys.argv[1]
config = Path("/config")
os.chown(config, 1000, 1000)
os.setgroups([])
os.setgid(1000)
os.setuid(1000)
os.umask(0o002)
for folder in (
    "tv",
    "movies",
    "downloads/incomplete",
    "downloads/tv",
    "downloads/movies",
):
    if app in ("sonarr", "radarr"):
        (Path("/media") / folder).mkdir(parents=True, exist_ok=True)

if app == "qbittorrent":
    path = config / "qBittorrent/qBittorrent.conf"
    path.parent.mkdir(exist_ok=True)
    ini = configparser.RawConfigParser(strict=False)
    ini.optionxform = str
    ini.read(path)
    for section in ("WebUI", "LegalNotice", "BitTorrent"):
        if not ini.has_section(section):
            ini.add_section(section)
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha512", os.environ["QBIT_PASSWORD"].encode(), salt, 100000
    )
    password = ":".join(base64.b64encode(x).decode() for x in (salt, digest))
    ini["WebUI"].update(
        {
            "Password_PBKDF2": f'"@ByteArray({password})"',
            "Username": "admin",
            "Address": "*",
            "ServerDomains": '"qbittorrent.entropymaker.com;servarr-qbittorrent-web;localhost"',
        }
    )
    ini["LegalNotice"]["Accepted"] = "true"
    ini["BitTorrent"].update(
        {
            # Start closed until the local scheduler checks Europe/Warsaw time.
            r"Session\QueueingSystemEnabled": "true",
            r"Session\MaxActiveDownloads": "0",
            r"Session\IgnoreSlowTorrentsForQueueing": "false",
            r"Session\DefaultSavePath": "/media/downloads",
            r"Session\TempPath": "/media/downloads/incomplete",
            r"Session\TempPathEnabled": "true",
        }
    )
    with path.open("w") as stream:
        ini.write(stream, space_around_delimiters=False)
elif app == "bazarr":
    path = config / "config/config.yaml"
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        settings = {
            "auth": {"apikey": os.environ["BAZARR"]},
            "general": {"use_sonarr": True, "use_radarr": True},
        }
        for name, port in (("sonarr", 80), ("radarr", 7878)):
            settings[name] = {
                "ip": "servarr-" + name,
                "port": port,
                "apikey": os.environ[name.upper()],
            }
        path.write_text(json.dumps(settings))
else:
    path = config / "config.xml"
    root = ET.parse(path).getroot() if path.exists() else ET.Element("Config")
    for key, value in {
        "ApiKey": os.environ[app.upper()],
        "AuthenticationMethod": "Forms",
        "AuthenticationRequired": "Enabled",
    }.items():
        element = root.find(key)
        if element is None:
            element = ET.SubElement(root, key)
        element.text = value
    ET.ElementTree(root).write(path)
