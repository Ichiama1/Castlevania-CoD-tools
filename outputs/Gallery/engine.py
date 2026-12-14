from pathlib import Path
import sys, json, hashlib, os, zipfile, struct, shutil, subprocess


HERE = Path(__file__).resolve().parent
WORK = HERE.parents[1]/"work"
OLD = WORK
sys.path.insert(0,str(OLD/"mod-manager"))
import manager as mm

VERSION = "1.15.0"
BASE = OLD/"mod-manager/state/1.15.0/base"
DATA = BASE/"assets/data"
_settings = mm.STATE / "settings.json"
EXE = mm.selected_executable(json.loads(_settings.read_text("utf8")) if _settings.exists() else {})

DLL = HERE/"Castlevania.dll"
STATE = WORK/"galeria"
PROFILE = STATE/VERSION/"modded"

def check():
    if (BASE/"version.txt").read_text().strip()!=VERSION or mm.digest(EXE)!=mm.PORT_115_HASH or mm.digest(BASE/"assets/default.xbe","sha1")!=mm.GAME_HASH:
        raise ValueError("A galeria requer a base americana 1.15.0 original.")
    if mm.digest(DLL)!="64ab20f0a870463d730c86c9731ee1decdf4c4236f698f6dd3ee89dfd927e988":
        raise ValueError("A DLL de observação mudou.")

def prepare(state, files):
    check()
    mm.STATE = state
    (state/VERSION).mkdir(parents=True,exist_ok=True)
    with mm.exclusive():
        # This private profile always uses the same immutable source as the manager.
        mm.private_base=lambda v: BASE
        mm.atomic_json(state/"library.json", [])
        mm.atomic_json(state/"settings.json", {"executable":str(EXE)})
        p=state/"observador.zip"
        with zipfile.ZipFile(p,'w') as out:
            out.writestr("mod.json",json.dumps({"name":"Castlevania Animation Gallery","game_version":VERSION}))
            out.write(DLL,mm.DLL)
            for name,body in files.items():
                out.writestr("assets/data/"+name,body)
        mod=mm.import_mod(p,[],VERSION)
        mod["enabled"]=True
        try:
            profile=mm.make_profile("modded",mm.version_mods([mod],VERSION),EXE,VERSION)
        finally:
            folder=state/"library"/mod["id"]
            if folder.resolve().parent==(state/"library").resolve():
                shutil.rmtree(folder)
        if mm.digest(profile/mm.DLL)!=mm.digest(DLL) or mm.digest(profile/mm.EXE)!=mm.PORT_115_HASH:
            raise ValueError("Perfil de teste divergente")
        for name,body in files.items():
            if (profile/"assets/data"/name).read_bytes()!=body: raise ValueError(name)
        return profile

def play(files):
    profile=prepare(STATE,files)
    return run_game(profile)

def run_game(profile):
    (profile/"gallery.bin").unlink(missing_ok=True)
    env={k:v for k,v in os.environ.items() if not k.startswith("CV_PAD_") and k!="CV_TELEMETRY"}
    env["XBE_VERBOSE"]="1"
    proc=subprocess.Popen([str(profile/mm.EXE)],cwd=profile,env=env)
    (profile/".game-pid").write_text(str(proc.pid))
    return proc


