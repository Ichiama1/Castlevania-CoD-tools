"""Local mod library and isolated launch profiles for Castlevania CoD PC."""
import argparse
from contextlib import contextmanager
import ctypes
import hashlib
import json
import msvcrt
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import struct
import subprocess
import sys
import time
import uuid
import zipfile


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
STATE = HERE / "state"
STOCK = Path(os.environ.get("COD_PORT_140", WORK / "port-1.4.0"))
TAR = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/tar.exe"
GAME_HASH = "423bc19b7ced263570dce5e7cd5d81954dfbe13c"
PORT_HASH = "6ece47993faacd3209068f8838e12948a06eed9e1f6c9cda76c989044bd5d5b2"
NEW_PORT = Path(os.environ.get("COD_PORT_1141", WORK / "port-1.14.1"))
NEW_VERSION = "1.14.1"
NEW_PORT_HASH = "a92598ed041f938300c7545fc36b90ce76233bd68037a09f5d1c38f4f0b9e4cb"
NEW_DLL_HASH = "6065177266472d5b66f190034f7af29c53aa47c4f2eaebe157eba7717656517d"
PORT_115 = Path(os.environ.get("COD_PORT_115", WORK / "port-1.15.0"))
VERSION_115 = "1.15.0"
PORT_115_HASH = "ea5f90dd7abbc16fb675e4eeccbd1f37afe8467ccca30d24ad86a9a907a5b8c2"
BUILD_115 = Path(os.environ.get("COD_BUILD_115", PORT_115))
DLL_115_HASH = "c1ebd32a1c0906014906f79faea5a2b653ac802e7bc9239b407c42b96d887566"
PORTS = {"1.4.0": STOCK, NEW_VERSION: NEW_PORT, VERSION_115: PORT_115}
BUILD_VERSIONS = {PORT_HASH: "1.4.0", NEW_PORT_HASH: NEW_VERSION, PORT_115_HASH: VERSION_115}
COMPATIBILITY = HERE / "compatibility.json"
CDAPI_COMPOSITION = HERE / "combinations/cdapi-cdmf.json"
MAX_FILE = 2 * 1024**3
MAX_TOTAL = 6 * 1024**3
MAX_ENTRIES = 8000
EXE = "Castlevania.exe"
DLL = "Castlevania.dll"
CDMF_API = "cdmf_api"
REQUIRES_CDMF = "requires_cdmf_api"
CDMF_FEATURES = "cdmf_features"
REQUIRES_CDMF_FEATURES = "requires_cdmf_features"
BGM = "assets/sound/bgm/bgm.cv2"
REDIRECT = subprocess.CREATE_NO_WINDOW

def atomic_json(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


@contextmanager
def exclusive():
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / "manager.lock").open("a+b") as lock:
        if not lock.tell():
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise ValueError("Outra operação do gerenciador já está em andamento.") from exc
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def digest(path, name="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, name).hexdigest()


def safe_parts(name):
    name = name.replace("\\", "/").removeprefix("./").rstrip("/")
    parts = name.split("/")
    if not name or any(
        p in ("", ".", "..") or p != p.rstrip(". ") or
        any(c in '<>:"|?*[]' or ord(c) < 32 for c in p) or
        re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\..*)?", p)
        for p in parts
    ):
        raise ValueError("O pacote contém um caminho inválido.")
    return parts


def destination(name):
    parts = safe_parts(name)
    lower = [p.casefold() for p in parts]
    if lower[-1] == DLL.casefold():
        if len(lower) == 1 or all(p not in ("assets", "compiler", "plugins") for p in lower[:-1]):
            return DLL
    if "assets" in lower:
        i = lower.index("assets")
        if len(lower) > i + 2 and lower[i + 1] in ("data", "sound", "movie"):
            return "/".join(parts[i:])
    if "textures" in lower:
        i = lower.index("textures")
        if len(lower) > i + 1:
            return "/".join(parts[i:])
    for folder in ("data", "sound", "movie"):
        if folder in lower[:-1]:
            return "assets/" + "/".join(parts[lower.index(folder):])
    if lower[-1].endswith(".dar"):
        return "assets/data/" + parts[-1]
    return None


def limited_copy(source, target, limit):
    written = 0
    while chunk := source.read(1024 * 1024):
        written += len(chunk)
        if written > limit:
            raise ValueError("O tamanho extraído excede o limite de importação.")
        target.write(chunk)
    return written


def validate_file(file, destination_path, size):
    suffix = file.suffix.casefold()
    if suffix not in {".dar", ".dll"}:
        return
    with file.open("rb") as stream:
        header = stream.read(32)
    if destination_path.casefold() == DLL.casefold() and header[:2] != b"MZ":
        raise ValueError("Castlevania.dll não tem um cabeçalho de executável Windows válido.")
    if suffix == ".dar":
        if len(header) < 32:
            raise ValueError(f"DAR incompleto: {destination_path}")
        magic, _, declared, _, count, table = struct.unpack_from("<6I", header)
        if magic != 0x82734927 or declared != size or table < 32 or table + count * 16 > size:
            raise ValueError(f"Cabeçalho DAR incompatível: {destination_path}")


def read_package(path, consume):
    suffix = path.suffix.casefold()
    if path.is_dir():
        if path.is_symlink() or path.is_junction():
            raise ValueError("Escolha uma pasta física de mod.")
        count = 0
        for directory, dirs, files in os.walk(path):
            dirs[:] = [d for d in dirs if not ((Path(directory) / d).is_symlink() or (Path(directory) / d).is_junction())]
            for filename in files:
                count += 1
                if count > MAX_ENTRIES:
                    raise ValueError("O pacote tem arquivos demais.")
                item = Path(directory) / filename
                if item.is_symlink() or not item.is_file():
                    continue
                label = item.relative_to(path).as_posix()
                if destination(label) or PurePosixPath(label).name.casefold() == "mod.json":
                    with item.open("rb") as src:
                        consume(label, src)
    elif suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            items = archive.infolist()
            if len(items) > MAX_ENTRIES:
                raise ValueError("O pacote tem arquivos demais.")
            for item in items:
                if item.is_dir():
                    continue
                if stat.S_ISLNK(item.external_attr >> 16):
                    raise ValueError("O pacote contém um link simbólico.")
                if destination(item.filename) or PurePosixPath(item.filename).name.casefold() == "mod.json":
                    with archive.open(item) as src:
                        consume(item.filename, src)
    elif suffix == ".rar":
        result = subprocess.run([str(TAR), "-tf", str(path)], capture_output=True, stdin=subprocess.DEVNULL,
                                creationflags=REDIRECT, check=False, timeout=90)
        if result.returncode:
            raise ValueError("Não foi possível ler o RAR. Confira se ele está completo e sem senha.")
        items = result.stdout.decode("utf-8", errors="strict").splitlines()
        if len(items) > MAX_ENTRIES:
            raise ValueError("O pacote tem arquivos demais.")
        for name in items:
            if name.endswith("/"):
                continue
            if not destination(name) and PurePosixPath(name).name.casefold() != "mod.json":
                continue
            # Stream one selected regular payload. The archiver never writes filesystem paths.
            with subprocess.Popen([str(TAR), "-xOf", str(path), "--", name], stdout=subprocess.PIPE,
                                  stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=REDIRECT) as proc:
                try:
                    consume(name, proc.stdout)
                except BaseException:
                    proc.kill()
                    raise
                if proc.wait(timeout=90):
                    raise ValueError("Não foi possível extrair um dos arquivos do RAR.")
    elif suffix == ".dar":
        with path.open("rb") as src:
            consume(path.name, src)
    else:
        raise ValueError("Escolha um RAR, ZIP, DAR ou uma pasta de mod.")


def write_mod(store, name, description="", group="", experimental=False):
    identifier = uuid.uuid4().hex
    target = STATE / "library" / identifier
    stage = target.with_name("." + identifier)
    mod = {"id": identifier, "name": name[:120], "description": description[:800],
           "group": group[:120], "experimental": experimental, "enabled": False, "files": []}
    seen = set()
    total = 0
    stage.mkdir(parents=True)
    try:
        for path, stream in store:
            if path.casefold() in seen:
                raise ValueError(f"O pacote repete o destino {path}.")
            seen.add(path.casefold())
            out = stage / path
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("wb") as dest:
                size = limited_copy(stream, dest, min(MAX_FILE, MAX_TOTAL-total))
            if not size:
                raise ValueError(f"Arquivo vazio ou sem conteúdo extraível: {path}")
            validate_file(out, path, size)
            total += size
            mod["files"].append({"path": path, "hash": digest(out), "size": size})
        if not mod["files"]:
            raise ValueError("Este pacote não contém arquivos instaláveis do port. Modelos do Blender precisam ser convertidos primeiro.")
        stage.replace(target)
        return mod
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def import_mod(path, mods, selected_version):
    if not path.exists():
        raise ValueError("O pacote não está mais disponível.")
    scratch = STATE / ("import-" + uuid.uuid4().hex)
    scratch.mkdir()
    metadata, paths = {}, {}
    total = 0

    def consume(name, src):
        nonlocal total
        if PurePosixPath(name.replace("\\", "/")).name.casefold() == "mod.json":
            if metadata:
                raise ValueError("O pacote contém mais de um mod.json.")
            raw = src.read(65537)
            if len(raw) > 65536:
                raise ValueError("mod.json excede o tamanho permitido.")
            info = json.loads(raw.decode("utf-8-sig"))
            if not isinstance(info, dict):
                raise ValueError("mod.json precisa conter um objeto JSON.")
            metadata.update(info)
            return
        mapped = destination(name)
        key = mapped.casefold()
        if key in paths:
            raise ValueError(f"O pacote repete o destino {mapped}.")
        item = scratch / str(len(paths))
        with item.open("wb") as out:
            total += limited_copy(src, out, min(MAX_FILE, MAX_TOTAL-total))
        paths[key] = mapped, item

    try:
        read_package(path, consume)
        for field in ("name", "description", "exclusive_group"):
            if field in metadata and not isinstance(metadata[field], str):
                raise ValueError(f"O campo {field} de mod.json deve ser texto.")
        version = metadata.get("game_version")
        if version is not None and (not isinstance(version, str) or version not in PORTS):
            raise ValueError("O pacote declara uma versão que este gerenciador ainda não oferece.")
        cdmf = {field: metadata[field] for field in (CDMF_API, REQUIRES_CDMF) if field in metadata}
        if cdmf:
            if len(cdmf) != 1 or any(type(api) is not int or api < 1 for api in cdmf.values()):
                raise ValueError("Declare uma versão inteira positiva da API do CDMF por pacote.")
            if version not in (NEW_VERSION, VERSION_115):
                raise ValueError(f"Declare game_version {NEW_VERSION} ou {VERSION_115} para este pacote do CDMF.")
            has_dll = DLL.casefold() in paths
            if CDMF_API in cdmf and (not has_dll or len(paths) != 1):
                raise ValueError("O mod-base CDMF deve fornecer somente Castlevania.dll.")
            if REQUIRES_CDMF in cdmf and has_dll:
                raise ValueError("O pacote de conteúdo do CDMF deve usar a DLL do mod-base.")
        for field, role in ((CDMF_FEATURES, CDMF_API), (REQUIRES_CDMF_FEATURES, REQUIRES_CDMF)):
            if field not in metadata:
                continue
            features = metadata[field]
            if (role not in cdmf or not isinstance(features, list) or not features or
                    any(not isinstance(feature, str) or not re.fullmatch(r"[a-z0-9-]{1,64}", feature)
                        for feature in features) or len(features) != len(set(features))):
                raise ValueError(f"Lista inválida de recursos do CDMF em {field}.")
            cdmf[field] = features
        fingerprint = {(name.casefold(), digest(item)) for name, item in paths.values()}
        if fingerprint:
            for existing in mods:
                if existing.get("game_version", "1.4.0") != (version or selected_version or "1.4.0"):
                    continue
                if fingerprint != {(f["path"].casefold(), f["hash"]) for f in existing["files"]}:
                    continue
                if (REQUIRES_CDMF in cdmf and existing.get("game_version") == version and
                        CDMF_API not in existing and REQUIRES_CDMF not in existing):
                    # Add dependency metadata to the exact content already installed.
                    return {**existing, **cdmf}
                raise ValueError("Este conteúdo já está na biblioteca.")

        def payloads():
            for name, item in paths.values():
                with item.open("rb") as stream:
                    yield name, stream

        item = write_mod(payloads(), metadata.get("name", "").strip() or path.stem,
                         metadata.get("description", "Importado de " + path.name),
                         metadata.get("exclusive_group", "").strip())
        item["game_version"] = version or selected_version or "1.4.0"
        item.update(cdmf)
        return item
    finally:
        shutil.rmtree(scratch)


def cdmf_providers(mod, mods):
    api = mod.get(REQUIRES_CDMF)
    features = set(mod.get(REQUIRES_CDMF_FEATURES, ()))
    return [candidate for candidate in mods if api is not None and
            candidate.get(CDMF_API) == api and candidate.get("game_version") == mod.get("game_version") and
            features.issubset(candidate.get(CDMF_FEATURES, ()))]


def missing_cdmf(mod, mods):
    api = mod.get(REQUIRES_CDMF)
    if api is not None and not any(provider["enabled"] for provider in cdmf_providers(mod, mods)):
        features = mod.get(REQUIRES_CDMF_FEATURES, ())
        if features:
            return f"{mod['name']} requer um mod-base CDMF (API {api}) ativo com {', '.join(features)}."
        return f"{mod['name']} requer o mod-base CDMF (API {api}) ativo."
    return None


def activate_cdmf_core(core, mods):
    """Switch the core in memory; the caller commits the library on success."""
    for item in mods:
        if CDMF_API in item and item.get("game_version") == core["game_version"]:
            item["enabled"] = item is core
    for item in mods:
        if (item["enabled"] and item.get("game_version") == core["game_version"] and
                (reason := missing_cdmf(item, mods))):
            raise ValueError(reason)
    if any(core["id"] in conflict["ids"] for conflict in
           conflicts(version_mods(mods, core["game_version"]))):
        raise ValueError("Desative os outros mods que fornecem Castlevania.dll antes de ativar o CDMF.")


def conflicts(mods):
    active = [mod for mod in mods if mod["enabled"]]
    found = [{"ids": [mod["id"]], "names": [mod["name"]], "reasons": [reason]}
             for mod in active if (reason := missing_cdmf(mod, active))]
    for i, left in enumerate(active):
        files = {p["path"].casefold(): p for p in left["files"]}
        for right in active[i + 1:]:
            reasons = []
            left_group, right_group = left["group"].casefold(), right["group"].casefold()
            if left_group and left_group == right_group:
                reasons.append("Mesmo grupo exclusivo: " + left["group"])
            for f in right["files"]:
                other = files.get(f["path"].casefold())
                if other and f["path"].casefold() == DLL.casefold() and (CDMF_API in left or CDMF_API in right):
                    reasons.append("O mod-base CDMF é o único fornecedor de Castlevania.dll neste perfil.")
                elif other and other["hash"] != f["hash"]:
                    reasons.append("Versões diferentes de " + f["path"])
            if reasons:
                found.append({"ids": [left["id"], right["id"]],
                              "names": [left["name"], right["name"]], "reasons": reasons})
    return found


def version_root(version):
    return STATE if version == "1.4.0" else STATE / version


def private_base(version="1.4.0"):
    home = version_root(version)
    home.mkdir(parents=True, exist_ok=True)
    base = home / "base"
    if (base / "ready").is_file():
        return base
    stock = BUILD_115 if version == VERSION_115 else PORTS[version]
    if digest(stock / "assets/default.xbe", "sha1") != GAME_HASH:
        raise ValueError("Verifique a pasta assets da instalação americana.")
    if version == VERSION_115 and digest(stock / DLL) != DLL_115_HASH:
        raise ValueError("A DLL limpa de referência 1.15.0 não corresponde à build testada.")
    if version == NEW_VERSION and digest(stock / DLL) != NEW_DLL_HASH:
        raise ValueError("A DLL limpa da instalação de referência 1.14.1 não corresponde à build testada.")
    stage = home / ("base-" + uuid.uuid4().hex)
    stage.mkdir()
    try:
        for file in (DLL, "msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll", "castlevania.toml"):
            shutil.copy2(stock / file, stage / file)
        shutil.copytree(stock / "assets", stage / "assets")
        if (stock / "version.txt").is_file():
            shutil.copy2(stock / "version.txt", stage / "version.txt")
        if (stock / "streamline").is_dir():
            shutil.copytree(stock / "streamline", stage / "streamline")
        (stage / "ready").touch()
        stage.replace(base)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return base


def same_game_running(pid, expected):
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.QueryFullProcessImageNameW.argtypes = (ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_uint32))
    k32.CloseHandle.argtypes = (ctypes.c_void_p,)
    handle = k32.OpenProcess(0x1000, False, pid)
    if not handle:
        return False
    try:
        size = ctypes.c_uint32(32768)
        value = ctypes.create_unicode_buffer(size.value)
        return k32.QueryFullProcessImageNameW(handle, 0, value, ctypes.byref(size)) and Path(value.value) == expected
    finally:
        k32.CloseHandle(handle)


def selected_executable(settings):
    default = next((p for p in (PORT_115, NEW_PORT, STOCK) if (p / EXE).is_file()), PORT_115)
    return Path(settings.get("executable", str(default / EXE)))


def check_executable(path):
    if path.suffix.casefold() != ".exe" or not path.is_file():
        raise ValueError("Selecione o executável do Castlevania, normalmente Castlevania.exe.")
    version = BUILD_VERSIONS.get(digest(path))
    if version is None:
        raise ValueError("O executável selecionado não corresponde às builds 1.4.0, 1.14.1 ou 1.15.0 testadas.")
    return path.resolve(), version


def resolve_cdapi_dll(mods):
    if not CDAPI_COMPOSITION.is_file():
        return mods
    recipes = json.loads(CDAPI_COMPOSITION.read_text(encoding="utf-8"))
    active = [mod for mod in mods if mod["enabled"] and mod["available"]]

    def has_dll(mod, expected):
        return {f["path"]: f["hash"] for f in mod["files"]} == {DLL: expected}

    cores = [mod for mod in active if CDMF_API in mod]
    if len(cores) != 1:
        return mods
    core, = cores
    for recipe in recipes:
        if not has_dll(core, recipe["combined"]):
            continue
        matches = [mod for mod in active if has_dll(mod, recipe["standalone"])]
        if len(matches) != 1:
            continue
        standalone, = matches
        try:
            for mod, expected in ((standalone, "standalone"), (core, "combined")):
                if digest(STATE / "library" / mod["id"] / DLL) != recipe[expected]:
                    return mods
        except OSError:
            return mods
        standalone["files"] = []
        standalone["compatibility"] = f"CDAPI atendida pela DLL compartilhada do CDMF {recipe['core_version']}."
        break
    return mods


def version_mods(mods, version):
    verified = json.loads(COMPATIBILITY.read_text(encoding="utf-8")) if version == NEW_VERSION and COMPATIBILITY.is_file() else {}
    result = []
    for item in mods:
        mod = dict(item)
        declared = item.get("game_version")
        mod["available"] = version == (declared or "1.4.0")
        mod["compatibility"] = f"Pacote importado para {declared}. Compatibilidade ainda não verificada." if declared else ""
        entry = verified.get(item["name"])
        fingerprint = {f["path"]: f["hash"] for f in item["files"]}
        if entry and fingerprint == entry["tested_files"]:
            mod["available"] = entry.get("available", True)
            mod["compatibility"] = entry["result"]
            if "description" in entry:
                mod["description"] = entry["description"]
            replacement = entry.get("replacement")
            if replacement:
                mod["files"] = [replacement if f["path"] == DLL else f for f in mod["files"]]
        elif not mod["available"]:
            mod["compatibility"] = "Indisponível na versão selecionada. Este pacote ainda não foi validado para ela."
        if mod["available"]:
            if CDMF_API in mod:
                mod["compatibility"] = f"Mod-base CDMF (API {mod[CDMF_API]})."
            elif REQUIRES_CDMF in mod:
                mod["compatibility"] = missing_cdmf(mod, mods) or f"Mod-base CDMF (API {mod[REQUIRES_CDMF]}) ativo."
        if not mod["available"] and (version == VERSION_115 or declared == VERSION_115):
            mod["enabled"] = False
        result.append(mod)
    if version == NEW_VERSION:
        return resolve_cdapi_dll(result)
    return resolve_cdapi_dll(result) if version == VERSION_115 else result


def make_profile(mode, mods, executable, version):
    if mode == "clean":
        mods = []
    else:
        unavailable = [m["name"] for m in mods if m["enabled"] and not m["available"]]
        if unavailable:
            raise ValueError("Desative os mods indisponíveis nesta versão: " + ", ".join(unavailable))
        for mod in mods:
            if mod["enabled"] and (reason := missing_cdmf(mod, mods)):
                raise ValueError(reason)
        if conflicts(mods):
            raise ValueError("Há conflitos entre os mods ativos. Desative um dos mods envolvidos.")
    profile = version_root(version) / mode
    pid_file = profile / ".game-pid"
    if pid_file.is_file() and same_game_running(int(pid_file.read_text()), profile / EXE):
        raise ValueError("Feche o jogo deste perfil antes de iniciá-lo novamente.")
    global BUILD_115
    PORTS[version] = executable.parent
    if version == VERSION_115 and not os.environ.get("COD_BUILD_115"):
        BUILD_115 = executable.parent
    base = private_base(version)
    active = [m for m in mods if m["enabled"]]
    signature = {"layout": 4, "executable": str(executable),
                 "files": {p["path"].casefold(): p["hash"] for m in active for p in m["files"]}}
    stamp = profile / ".profile.json"
    if stamp.is_file() and json.loads(stamp.read_text()) == signature:
        return profile
    stage = profile.with_name(mode + "-staging-" + uuid.uuid4().hex)
    old = profile.with_name(mode + "-old-" + uuid.uuid4().hex)
    stage.mkdir()
    try:
        for p in base.iterdir():
            if p.name in ("textures", EXE):
                continue
            if p.is_dir():
                shutil.copytree(p, stage / p.name, copy_function=os.link)
            elif p.name != "ready":
                shutil.copy2(p, stage / p.name)
        shutil.copy2(executable, stage / EXE)
        for mod in active:
            for f in mod["files"]:
                p = f["path"]
                target = stage / p
                target.parent.mkdir(parents=True, exist_ok=True)
                # Overlay files must never write through a base hardlink.
                if target.exists():
                    target.unlink()
                if "source" in f:
                    source = HERE / f["source"]
                    if digest(source) != f["hash"]:
                        raise ValueError("A DLL adaptada mudou desde o teste: " + mod["name"])
                else:
                    source = STATE / "library" / mod["id"] / p
                shutil.copy2(source, target)
        previous_config = profile / "castlevania.toml"
        if previous_config.is_file():
            shutil.copy2(previous_config, stage / "castlevania.toml")
        if (stage / DLL).stat().st_mtime < (stage / EXE).stat().st_mtime:
            now = max(time.time(), (stage / EXE).stat().st_mtime + 1)
            os.utime(stage / DLL, (now, now))
        atomic_json(stage / ".profile.json", signature)
        moved = []
        if profile.exists():
            profile.replace(old)
        try:
            for folder in ("hdd", "cache", "logs", "CrashDumps"):
                if (old / folder).exists():
                    (old / folder).replace(stage / folder)
                    moved.append(folder)
            stage.replace(profile)
        except BaseException:
            for folder in moved:
                (stage / folder).replace(old / folder)
            if old.exists():
                old.replace(profile)
            raise
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    if old.exists():
        shutil.rmtree(old)
    return profile


def invoke(args):
    with exclusive():
        database = STATE / "library.json"
        settings_file = STATE / "settings.json"
        settings = json.loads(settings_file.read_text(encoding="utf-8")) if settings_file.exists() else {}
        if not database.exists():
            atomic_json(database, [])
        mods = json.loads(database.read_text(encoding="utf-8"))
        executable = selected_executable(settings)
        try:
            executable, version = check_executable(executable)
        except (OSError, ValueError):
            version = None
        message = ""
        if args.action == "set-executable":
            if len(args.values) != 1:
                raise ValueError("Selecione um executável.")
            executable, version = check_executable(Path(args.values[0]))
            settings["executable"] = str(executable)
            atomic_json(settings_file, settings)
            message = "Executável " + version + " selecionado."
        elif args.action == "import":
            errors = []
            for value in args.values:
                try:
                    mod = import_mod(Path(value), mods, version)
                    current = next((i for i, item in enumerate(mods) if item["id"] == mod["id"]), None)
                    if current is None:
                        mods.append(mod)
                    else:
                        mods[current] = mod
                    atomic_json(database, mods)
                except (ValueError, OSError, RuntimeError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
                    errors.append(f"{Path(value).name}: {exc}")
            message = "\n".join(errors) if errors else "Importação concluída. Ative os mods que quiser usar."
        elif args.action in {"toggle", "delete"}:
            identifier = args.values[0]
            mod = next((m for m in mods if m["id"] == identifier), None)
            if mod is None:
                raise ValueError("O mod não está mais na biblioteca.")
            if CDMF_API in mod and mod["enabled"] and (args.action == "delete" or args.values[1] == "off"):
                remaining = [item for item in mods if item is not mod]
                dependents = [item["name"] for item in remaining if item["enabled"] and
                              mod in cdmf_providers(item, mods) and missing_cdmf(item, remaining)]
                if dependents:
                    raise ValueError("Desative primeiro os pacotes que usam o CDMF. " + ", ".join(dependents))
            if args.action == "toggle":
                enable = args.values[1] == "on"
                if enable and not version_mods([mod], version)[0]["available"]:
                    raise ValueError("Este mod está indisponível na versão selecionada.")
                if enable and CDMF_API in mod:
                    activate_cdmf_core(mod, mods)
                elif enable and (reason := missing_cdmf(mod, mods)):
                    providers = cdmf_providers(mod, mods)
                    if len(providers) != 1:
                        raise ValueError(reason)
                    provider = providers[0]
                    activate_cdmf_core(provider, mods)
                    message = "Mod-base CDMF ativado junto com " + mod["name"] + "."
                mod["enabled"] = enable
                atomic_json(database, mods)
            else:
                mods.remove(mod)
                atomic_json(database, mods)
                folder = STATE / "library" / mod["id"]
                if folder.exists():
                    shutil.rmtree(folder)
                message = f"{mod['name']} foi excluído da biblioteca."
        elif args.action in {"prepare", "play"}:
            mode = args.values[0]
            if mode not in {"clean", "modded"}:
                raise ValueError("Perfil inválido.")
            if version is None:
                raise ValueError("Selecione um executável compatível na aba Executável.")
            profile = make_profile(mode, version_mods(mods, version), executable, version)
            if args.action == "play":
                env = {k: v for k, v in os.environ.items() if not k.startswith("CV_PAD_") and k != "CV_TELEMETRY"}
                with open(os.devnull, "wb") as sink:
                    proc = subprocess.Popen([str(profile / EXE)], cwd=profile, env=env, stdin=subprocess.DEVNULL,
                                            stdout=sink, stderr=sink, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
                (profile / ".game-pid").write_text(str(proc.pid))
                message = "Castlevania iniciado."
            else:
                message = str(profile)
        resolved = version_mods(mods, version)
        return {"mods": resolved, "conflicts": conflicts(resolved), "message": message,
                "executable": str(executable), "version": version}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["state", "import", "toggle", "delete", "play", "prepare", "set-executable"])
    parser.add_argument("values", nargs="*")
    args = parser.parse_args()
    try:
        print(json.dumps(invoke(args), ensure_ascii=True))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=True))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
