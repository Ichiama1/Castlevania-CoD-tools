"""Confere os produtos da compilação sem abrir o jogo."""
import sys
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
import json

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "outputs/Gallery"))
import engine
import integracao
import oponentes
import eventos
import squeletion

def verify(name, data, expected):
    if sha256(data).hexdigest() != expected:
        raise SystemExit(f"Compilação divergente em {name}. Verifique a versão do port e do compilador.")
    print(f"OK  {name}")

if __name__ == "__main__":
    verify("Gallery", engine.DLL.read_bytes(), "64ab20f0a870463d730c86c9731ee1decdf4c4236f698f6dd3ee89dfd927e988")
    for module in [integracao, oponentes, eventos]:
        with ZipFile(module.CORE) as z:
            if z.testzip() or sorted(z.namelist()) != ["Castlevania.dll", "mod.json"]:
                raise SystemExit(f"Pacote inválido em {module.CORE.name}")
            verify(module.CORE.name, z.read("Castlevania.dll"), module.DIGEST)
    recipe = json.loads(engine.mm.CDAPI_COMPOSITION.read_text("utf8"))[-4]
    for prefix, key in [("extensions", "standalone"), ("extensions-cdmf", "combined")]:
        p = root / "work/cdapi" / f"package-{prefix}-1.15.0" / "Castlevania.dll"
        verify(prefix, p.read_bytes(), recipe[key])
    if squeletion.automatic(["Hips","Head"]) != {1:"Hips",19:"Head"}:
        raise SystemExit("Falha ao associar os ossos.")
    print("OK  New Bones")
