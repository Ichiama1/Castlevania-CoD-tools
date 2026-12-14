from build import HERE,ROOT,mm,DLL
from registro import PACK
from pathlib import Path
import sys
sys.path.insert(0,str(HERE.parent/'Fase2'))
from engine import check,BASE,EXE,VERSION,hashlib,json,zipfile
from library import require
def sha(data):return hashlib.sha256(data).hexdigest()
def profile(state,pack,core=HERE/DLL):
    check()
    mods=[]
    mm.STATE=state
    mm.private_base=lambda v:BASE
    (state/VERSION).mkdir(parents=True,exist_ok=True)
    with mm.exclusive():
        path=state/'library.json'
        prev=json.loads(path.read_text('utf8')) if path.is_file() else []
        pending=[core]+([pack] if pack else [])
        for archive in pending:
            with zipfile.ZipFile(archive) as z:
                hashes={p:sha(z.read(p)) for p in z.namelist() if p!='mod.json'}
            item=next((x for x in prev if {v['path']:v['hash'] for v in x['files']}==hashes),None)
            if item is None:item=mm.import_mod(archive,mods,VERSION)
            item['enabled']=True
            mods.append(item)
        mm.atomic_json(path,mods)
        mm.atomic_json(state/'settings.json',{'executable':str(EXE)})
        chosen=mm.version_mods(mods,VERSION)
        require(not mm.conflicts(chosen),str(mm.conflicts(chosen)))
        target=mm.make_profile('modded',chosen,EXE,VERSION)
        require(mm.digest(target/mm.EXE)==mm.PORT_115_HASH and mm.digest(target/'assets/default.xbe','sha1')==mm.GAME_HASH)
        for archive in pending:
            with zipfile.ZipFile(archive) as z:
                for key in z.namelist():
                    if key!='mod.json':require((target/key).read_bytes()==z.read(key))
        print(target,mm.digest(target/mm.DLL),flush=True)
        return target

