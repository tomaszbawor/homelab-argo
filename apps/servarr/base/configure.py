"""Reconcile managed media settings. Never log API payloads or credentials."""

import http.cookiejar
import json
import os
import urllib.parse as p
import urllib.request as u

http = u.build_opener(u.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def call(url, data=None, headers=None, method=None, form=False):
    headers = dict(headers or {})
    if data is not None:
        if form:
            data = p.urlencode(data).encode()
        else:
            headers["Content-Type"] = "application/json"
            data = json.dumps(data).encode()
    with http.open(u.Request(url, data, headers, method=method), timeout=30) as resp:
        body = resp.read()
        if body:
            try:
                return json.loads(body)
            except ValueError:
                return body.decode()


ports = {"sonarr": 80, "radarr": 7878, "prowlarr": 9696}


def host(a):
    return f"http://servarr-{a}:{ports[a]}"


def arr(a, path, data=None, method=None):
    v = 1 if a == "prowlarr" else 3
    return call(
        f"{host(a)}/api/v{v}/{path}", data, {"X-Api-Key": os.environ[a.upper()]}, method
    )


def upsert(a, kind, impl, name, fields, **params):
    existing = next((x for x in arr(a, kind) if x["name"] == name), None)
    obj = existing or next(
        x for x in arr(a, kind + "/schema") if x["implementation"] == impl
    )
    obj.update(params, name=name)
    for field in obj["fields"]:
        if field["name"] in fields:
            field["value"] = fields[field["name"]]
    if existing:
        arr(a, kind + "/" + str(obj["id"]), obj, "PUT")
    else:
        arr(a, kind, obj)


def accounts():
    for a in ports:
        cfg = arr(a, "config/host")
        if not cfg.get("username"):
            password = os.environ["ARR_PASSWORD"]
            cfg.update(
                username="admin",
                password=password,
                passwordConfirmation=password,
                authenticationMethod="forms",
                authenticationRequired="enabled",
            )
            arr(a, "config/host/" + str(cfg["id"]), cfg, "PUT")
        print(a, arr(a, "system/status")["version"])


def downloads():
    q = "http://servarr-qbittorrent-web:8080/api/v2/"
    auth = dict(username="admin", password=os.environ["QBIT_PASSWORD"])
    call(q + "auth/login", auth, form=True)
    prefs = dict(
        save_path="/media/downloads",
        temp_path="/media/downloads/incomplete",
        temp_path_enabled=True,
        max_active_downloads=3,
        max_active_torrents=6,
        queueing_enabled=True,
        max_connec=300,
        max_connec_per_torrent=60,
        max_ratio_enabled=True,
        max_ratio=2.0,
        max_ratio_act=0,
    )
    call(q + "app/setPreferences", dict(json=json.dumps(prefs)), form=True)
    categories = call(q + "torrents/categories")
    for a, folder, category in [
        ("sonarr", "tv", "tvCategory"),
        ("radarr", "movies", "movieCategory"),
    ]:
        save = "/media/downloads/" + folder
        if categories.get(folder, {}).get("savePath") != save:
            action = "editCategory" if folder in categories else "createCategory"
            call(
                q + "torrents/" + action,
                dict(category=folder, savePath=save),
                form=True,
            )
        root = "/media/" + folder
        if not any(r["path"] == root for r in arr(a, "rootfolder")):
            arr(a, "rootfolder", dict(path=root))
        media = arr(a, "config/mediamanagement")
        if not media["copyUsingHardlinks"]:
            media["copyUsingHardlinks"] = True
            arr(a, "config/mediamanagement/" + str(media["id"]), media, "PUT")
        fields = dict(auth, host="servarr-qbittorrent-web", port=8080, useSsl=False)
        fields[category] = folder
        upsert(
            a,
            "downloadclient",
            "QBittorrent",
            "qBittorrent",
            fields,
            enable=True,
            priority=1,
            removeCompletedDownloads=False,
            removeFailedDownloads=False,
        )
        upsert(
            "prowlarr",
            "applications",
            a.title(),
            a.title(),
            dict(
                prowlarrUrl=host("prowlarr"),
                baseUrl=host(a),
                apiKey=os.environ[a.upper()],
            ),
            syncLevel="fullSync",
        )
        print(a, "root, qBittorrent and Prowlarr OK")
    call(q + "auth/logout", {}, form=True)


def jellyfin():
    url = "http://servarr-jellyfin:8096/"
    auth = dict(Username="admin", Pw=os.environ["JELLYFIN_PASSWORD"])
    if not call(url + "System/Info/Public")["StartupWizardCompleted"]:
        call(
            url + "Startup/Configuration",
            dict(
                UICulture="pl-PL",
                MetadataCountryCode="PL",
                PreferredMetadataLanguage="pl",
            ),
        )
        call(url + "Startup/User")
        call(url + "Startup/User", dict(Name="admin", Password=auth["Pw"]))
        call(
            url + "Startup/RemoteAccess",
            dict(EnableRemoteAccess=True, EnableAutomaticPortMapping=False),
        )
        call(url + "Startup/Complete", {})
    headers = {
        "Authorization": 'MediaBrowser Client="GitOps", Device="Kubernetes", DeviceId="gitops", Version="1"'
    }
    session = call(url + "Users/AuthenticateByName", auth, headers)
    headers["Authorization"] += ', Token="' + session["AccessToken"] + '"'
    try:
        user = session["User"]
        policy = user["Policy"]
        if (
            not policy["EnableAudioPlaybackTranscoding"]
            or not policy["EnableVideoPlaybackTranscoding"]
        ):
            policy.update(
                EnableAudioPlaybackTranscoding=True,
                EnableVideoPlaybackTranscoding=True,
            )
            call(url + "Users/" + user["Id"] + "/Policy", policy, headers)
        libraries = call(url + "Library/VirtualFolders", headers=headers)
        added_library = False
        for folder, name, kind in [
            ("tv", "Seriale", "tvshows"),
            ("movies", "Filmy", "movies"),
        ]:
            path = "/media/" + folder
            if not any(path in lib["Locations"] for lib in libraries):
                query = p.urlencode(
                    dict(
                        name=name,
                        collectionType=kind,
                        paths=path,
                        refreshLibrary="false",
                    )
                )
                call(url + "Library/VirtualFolders?" + query, {}, headers)
                added_library = True
        if added_library:
            call(url + "Library/Refresh", {}, headers)
        print("Jellyfin OK")
    finally:
        call(url + "Sessions/Logout", {}, headers)


def seerr():
    url = "http://servarr-seerr:5055/api/v1/"
    login = dict(
        username="admin", password=os.environ["JELLYFIN_PASSWORD"], serverType=2
    )
    initialized = call(url + "settings/public")["initialized"]
    if not initialized:
        login.update(hostname="servarr-jellyfin", port=8096, useSsl=False, urlBase="")
    try:
        call(url + "auth/jellyfin", login)
    except u.HTTPError as error:
        if initialized or error.code != 500:
            raise
        login.pop("hostname")
        call(url + "auth/jellyfin", login)
    for a, folder in [("sonarr", "tv"), ("radarr", "movies")]:
        target = "WEB-1080p" if a == "sonarr" else "HD Bluray + WEB"
        profile = next(x for x in arr(a, "qualityprofile") if x["name"] == target)
        cfg = dict(
            name=a.title(),
            hostname="servarr-" + a,
            port=ports[a],
            apiKey=os.environ[a.upper()],
            useSsl=False,
            baseUrl="",
            activeProfileId=profile["id"],
            activeProfileName=profile["name"],
            activeDirectory="/media/" + folder,
            isDefault=True,
            is4k=False,
            enableScan=True,
            enableAutomaticSearch=True,
            tags=[],
            tagRequests=False,
        )
        if a == "sonarr":
            cfg.update(enableSeasonFolders=True)
        else:
            cfg.update(minimumAvailability="released")
        endpoint = url + "settings/" + a
        current = next((x for x in call(endpoint) if x["name"] == cfg["name"]), None)
        if current:
            call(endpoint + "/" + str(current["id"]), cfg, method="PUT")
        else:
            call(endpoint, cfg)
    if not initialized:
        libs = call(url + "settings/jellyfin/library?sync=true")
        if not libs:
            raise RuntimeError("Jellyfin libraries are not available")
        call(
            url + "settings/jellyfin/library?enable=" + ",".join(x["id"] for x in libs)
        )
        call(url + "settings/initialize", {})
    call(url + "auth/logout", {})
    print("Seerr OK")


def bazarr():
    url = "http://servarr-bazarr:6767/api/system/"
    headers = {"X-API-KEY": os.environ["BAZARR"]}
    if not call(url + "languages/profiles", headers=headers):
        profile = dict(
            name="PL + EN",
            profileId=1,
            cutoff=None,
            originalFormat=False,
            mustContain=[],
            mustNotContain=[],
            items=[
                dict(
                    id=i,
                    language=lang,
                    forced="False",
                    hi="False",
                    audio_exclude="False",
                )
                for i, lang in enumerate(("pl", "en"), 1)
            ],
        )
        data = [
            ("languages-enabled", "pl"),
            ("languages-enabled", "en"),
            ("languages-profiles", json.dumps([profile])),
        ]
        for kind in ("serie", "movie"):
            data.extend(
                [
                    (f"settings-general-{kind}_default_enabled", "true"),
                    (f"settings-general-{kind}_default_profile", "1"),
                ]
            )
        call(url + "settings", data, headers, form=True)
    providers = ["napiprojekt", "embeddedsubtitles", "tvsubtitles", "yifysubtitles"]
    if set(
        call(url + "settings", headers=headers)["general"]["enabled_providers"]
    ) != set(providers):
        call(
            url + "settings",
            [("settings-general-enabled_providers", x) for x in providers],
            headers,
            form=True,
        )
    print("Bazarr OK")


def cleanup():
    url = "http://servarr-cleanuparr:11011/api/"
    login = dict(username="admin", password=os.environ["ARR_PASSWORD"])
    if not call(url + "auth/status")["setupCompleted"]:
        try:
            call(url + "auth/setup/account", login)
        except u.HTTPError as error:
            if error.code != 409:
                raise
        call(url + "auth/setup/complete", {})
    session = call(url + "auth/login", login)
    h = {"Authorization": "Bearer " + session["tokens"]["accessToken"]}
    config = url + "configuration/"
    general = call(config + "general", headers=h)
    if not general["dryRun"]:
        call(config + "general", dict(general, dryRun=True), h, "PUT")
    for a in ("sonarr", "radarr"):
        if not any(
            x["name"] == a.title() for x in call(config + a, headers=h)["instances"]
        ):
            call(
                config + a + "/instances",
                dict(
                    enabled=True,
                    name=a.title(),
                    url=host(a),
                    apiKey=os.environ[a.upper()],
                    version=3,
                ),
                h,
            )
    if not any(
        x["name"] == "qBittorrent"
        for x in call(config + "download_client", headers=h)["clients"]
    ):
        call(
            config + "download_client",
            dict(
                enabled=True,
                name="qBittorrent",
                typeName="qBittorrent",
                host="http://servarr-qbittorrent-web:8080",
                username="admin",
                password=os.environ["QBIT_PASSWORD"],
            ),
            h,
        )
    print("Cleanuparr dry run OK")


def indexers():
    current = {x["name"] for x in arr("prowlarr", "indexer")}
    wanted = {
        "LimeTorrents",
        "The Pirate Bay",
        "Anime Tosho",
        "Nyaa.si",
        "showRSS",
    } - current
    if not wanted:
        return
    schemas = arr("prowlarr", "indexer/schema")
    for name in sorted(wanted):
        obj = next(
            (
                x
                for x in schemas
                if x["name"] == name and x["implementation"] == "Cardigann"
            ),
            None,
        )
        if not obj:
            print("No schema:", name)
            continue
        obj.update(enable=True, appProfileId=1, priority=25)
        for f in obj["fields"]:
            if f["name"] == "baseUrl":
                f["value"] = obj["indexerUrls"][0]
        try:
            arr("prowlarr", "indexer", obj)
            print(name, "OK")
        except (u.URLError, TimeoutError) as error:
            print(name, "unavailable", getattr(error, "code", None))


def flare():
    if not any(
        item["name"] == "FlareSolverr" for item in arr("prowlarr", "indexerproxy")
    ):
        tag = next(
            (x for x in arr("prowlarr", "tag") if x["label"] == "flaresolverr"), None
        )
        if not tag:
            tag = arr("prowlarr", "tag", dict(label="flaresolverr"))
        upsert(
            "prowlarr",
            "indexerproxy",
            "FlareSolverr",
            "FlareSolverr",
            dict(host="http://servarr-flaresolverr:8191", requestTimeout=60),
            tags=[tag["id"]],
        )


accounts()
downloads()
jellyfin()
seerr()
bazarr()
cleanup()
flare()
indexers()
for app in ("sonarr", "radarr"):
    if not arr(app, "indexer"):
        raise RuntimeError(f"No indexers available for {app}")
    if not arr(app, "config/mediamanagement")["copyUsingHardlinks"]:
        raise RuntimeError(f"Hardlinks disabled for {app}")
