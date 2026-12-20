"""Opt-in end-to-end test of the signed app with immutable, locally provisioned inputs."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

app=Path(sys.argv[1]).resolve(strict=True)
resources=app/"Contents/Resources"
runtime=resources/"Runtime"
root=Path(__file__).resolve().parents[1]
fixtures=root/".local-ai/eval/inputs"
sys.path.insert(0,str(root/"installer"))
import cp2077_mods as mods
game=Path(os.environ["NIGHTCITY_TEST_ROOT"])
if (not game.is_absolute() or game.resolve(strict=True) != game or game.parent.parent != Path("/private/tmp")
        or not game.parent.name.startswith("nc-regress.") or game.name != "executable-only"):
    raise ValueError("A disposable executable-only fixture is required")
dll=fixtures/"input_loader.dll"
cases=json.loads((root/"evaluation/holdouts.json").read_text())["plugins"]
expected=cases[0]["dll_sha256"]
assert mods.digest(dll)==expected

def call(item,language):
    with TemporaryDirectory() as tmp:
        req={"command":"dll-trial","zip":str(item),"profile":"native","game":str(game),"source":tmp}
        env={"PYTHONHOME":str(runtime),"PATH":"/usr/bin:/bin","HOME":str(Path.home()),"TMPDIR":tmp,
             "NIGHTCITY_LANG":language,"NIGHTCITY_PROGRESS":"1"}
        run=subprocess.run([runtime/"bin/python3.14","-B","-s","-S",resources/"bridge.py"],env=env,cwd=tmp,
                           input=json.dumps(req),capture_output=True,text=True,timeout=240)
        assert not run.returncode,run.stderr[-1100:]
        try:
            reply=json.loads(run.stdout)
        except ValueError:
            raise AssertionError((run.stdout[-350:],run.stderr[-450:]))
        print(item.name,language,reply["message"],flush=True)
        if not reply["ok"]:
            print(run.stderr[-650:],flush=True)
        assert not any(Path(tmp).glob("nightcity-trial-*")), "Scratch workspace leaked"
        assert not any(Path(tmp).rglob("*.dylib")), "Native output escaped its workspace"
        assert not any(Path(tmp).rglob("*.zip")), "Unexpected package"
        assert not any(Path(tmp).rglob("StateProbe")), "State probe leaked"
        return reply

def config_hashes():
    return {name:mods.digest(mods.game_path(game,"r6/config/"+name)) for name in ("inputUserMappings.xml","inputContexts.xml")}

sys.path.insert(0, str(root/"evaluation"))
from platform_evidence import recorded_events, routing
recorded = bool(recorded_events(game))
status = routing(game)["status"]
before=config_hashes()
for item,lang in [(dll,"zh"),(fixtures/"only.zip","en")]:
    reply=call(item,lang)
    assert reply["ok"] and "18/18" in reply["message"], reply
    assert set(reply)=={"ok","message","details"}
    lines = " ".join(reply["details"])
    assert ("模型比较了 4 组候选项" if lang=="zh" else "compared 4 sets of alternatives") in lines
    assert ("0 个文件分组和 0 项行为判断" if lang=="zh" else "0 file assignments and 0 behavior decisions") in lines
    assert ("交换选项位置时" if lang=="zh" else "top choice changed with option order") in lines
    assert ("其中 16 项" if lang=="zh" else "16 also matched recordings") in lines
    assert "input_loader.log" in lines and ("两项差异" if lang=="zh" else "Two behaviors differ") in lines
    assert ("已跳过游戏内加载" if lang=="zh" else "In-game loading skipped") in lines
    assert "red4ext/plugins/input_loader/input_loader.dylib" in lines
    assert "red4ext/plugins/input_loader/inputUserMappings.xml" in lines
    assert ("已核对 RED4ext" if lang=="zh" else "RED4ext dependencies") in lines
    assert ("缓存只在 BaseInitialization.OnExit" if lang=="zh" else "only at BaseInitialization.OnExit") in lines
    if recorded:
        assert ("8 次状态转换" if lang=="zh" else "8 state transitions") in lines
    else:
        assert ("模拟状态序列" if lang=="zh" else "simulated sequence") in lines
    if status == "absent":
        assert ("没找到指向" if lang=="zh" else "No matching cache settings") in lines
    print("Trace origin:", "recorded" if recorded else "synthetic", "Platform settings:", status, flush=True)
    assert expected in reply["details"][0] and "BaseInitialization.OnExit" in reply["details"]
    assert any(x in reply["message"] for x in ("未生成安装包","No package created"))
    assert any(x in " ".join(reply["details"]) for x in ("已拦截 9 种", "Rejected 9 invalid"))
    assert any(x in " ".join(reply["details"]) for x in ("两次回退","two rollbacks"))
    assert any(x in " ".join(reply["details"]) for x in ("已验证本地备用 XML","Local XML fallback verified"))
    assert any(x in " ".join(reply["details"]) for x in ("缓存回退与外部修改保护已通过","Cache rollback and external edit protection passed"))

# Test the unsupported families as failures. Only the partial state probe may compile. No plugin can be emitted.
for row in cases[1:]:
    item=fixtures/row["fixture"]
    assert row["split"]=="test-only" and row["oracle"] in ("observations-only","lifecycle-partial-v1")
    assert mods.digest(item)==row["dll_sha256"]
    for language in ("en","zh"):
        blocked=call(item,language)
        assert blocked["ok"] is False and set(blocked)=={"ok","message","details"}, blocked
        assert row["dll_sha256"] in blocked["details"][0]
        if item.name=="red-data.dll":
            assert len(blocked["details"])==1
            assert ("No supported game-state" if language=="en" else "未识别到") in blocked["message"]
        else:
            assert set(blocked["details"][1:4])=={"Shutdown.OnEnter","Running.OnEnter","Running.OnUpdate"}
            assert ("3 callbacks" if language=="en" else "3 个回调") in blocked["message"]
            assert "11/11" in blocked["message"]
            assert ("simulated Mac loader" if language=="en" else "调度规则模拟") in " ".join(blocked["details"])
            assert ("texture changes" if language=="en" else "纹理替换") in " ".join(blocked["details"])
            assert ("No model inference" if language=="en" else "未使用模型推断") in " ".join(blocked["details"])
with TemporaryDirectory() as tmp:
    archive=Path(tmp)/"renamed.zip"
    with ZipFile(archive,"w") as z:
        z.writestr("nested/unknown.DLL",(fixtures/"lunar-phases.dll").read_bytes())
    replay=call(archive,"en")
    assert not replay["ok"] and "11/11" in replay["message"] and "No package created" in replay["message"]
with TemporaryDirectory() as tmp:
    file=Path(tmp)/"mixed.zip"
    with ZipFile(file,"w") as archive:
        archive.writestr("only.dll",dll.read_bytes())
        archive.writestr("more.ini","")
    assert not call(file,"en")["ok"]
assert mods.digest(dll)==expected and before==config_hashes()
print("Verified signed bridge, both languages, both input forms, cleanup and rejection.")
