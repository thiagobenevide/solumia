#!/usr/bin/env python3
"""Dark video pipeline: narration + script → scenes → media → edit in FilmCraft → thumbnail.

Usage:
  ./dark all <project>            runs every stage in sequence
  ./dark transcribe <project>     1. narration → transcricao.json (timed words)
  ./dark clean <project>          1b. cuts retakes and off-script speech → narracao.wav + cortes.txt
  ./dark parts <project>          script in numbered parts to record with "Corte/Cancela parte N"
  ./dark scenes <project>         2. script + transcription → plano.json (scenes and search terms)
  ./dark curate <project> [--redo]   2b. local LLM: search term, media kind and mood of each scene
  ./dark evaluate <project>       3a. local vision grades the media of each scene and swaps what does not fit
  ./dark graphics <project> [--render-only]   3b. animated graphics (quotes, numbers, chapters) → graficos/
  ./dark fetch <project> [--redo] [--scenes 3,5]
                                  3. downloads images/videos of each scene to midia/
  ./dark review <project> [--scenes 3,5]   sheets revisao_NN.jpg (16 scenes each) to check the media
  ./dark summary <project> [--scenes 3,5] [--no-text]   plan in one line per scene
  ./dark words <project> [--from S] [--to S]   time of each spoken word
  ./dark adjust <project> [file.jsonl]   applies partial edits to the plan (JSON Lines, or stdin)
  ./dark frames <project> [--n 8]   sheet quadros.jpg with frames of final.mp4
  ./dark assemble <project>       4. builds the timeline in FilmCraft → projeto.fcproj + final.mp4
  ./dark open <project>           opens projeto.fcproj in FilmCraft (manual editing)
  ./dark export <project>         re-exports final.mp4 from the hand-edited projeto.fcproj
  ./dark thumb <project>          5. thumbnails (concepts → RealVisXL → 3 variants for A/B testing)
  ./dark scripts [channel] [--status S]   scripts of the Obsidian vault
  ./dark import <channel:NNN[letter] | file.md> [--audio X.wav]   creates the project (script, sources, audio);
                                  channel:5a = Short 005a (9:16), channel:5 = long video 005 (16:9)
  ./dark script <channel:N> [--to M]   writes scripts of the plan to the vault (local LLM, open sources, no Claude)
  ./dark library [stats|search terms|import|describe]   media kept and reused across videos
  ./dark panel [--port 8765]      web panel (pick scripts, follow along, review cuts and scenes)
  ./dark status [<project>]       stages: done, running (with estimate), failed
  ./dark log <project> [--stage assemble] [--errors] [--debug]   latest events

<project> is the episode "channel-NNN" (folder projetos/<canal>/<NNN>/, created by `import`) or a path.
"""

import argparse
import json
import sys
from pathlib import Path

from esteira.core import events
from esteira.project import ROOT, Project, episodes, folder_ep


def resolve(name):
    p = Path(name)
    return Project(p if p.exists() and "/" in name else folder_ep(name))


def stage(name):
    def run(a):
        p = resolve(a.project)
        print(f"▶ {name}: {p.ep}")
        with events.stage(p, name):
            _run(name, p, a)
    return run


def _run(name, p, a):
    if name == "transcribe":
        from esteira.transcribe import transcribe
        transcribe(p, p.cfg)
    elif name == "clean":
        from esteira.cuts import aplicar
        aplicar(p, refazer=a.redo)
    elif name == "scenes":
        from esteira.scenes import generate_scenes
        generate_scenes(p)
    elif name == "fetch":
        from esteira.media import fetch
        fetch(p, refazer=a.redo, cenas=_scene_ids(a.scenes))
    elif name == "review":
        from esteira.media import review
        review(p, cenas=_scene_ids(a.scenes))
    elif name == "frames":
        from esteira.media import frames
        frames(p, a.n)
    elif name == "curate":
        from esteira.curation import curate
        curate(p, refazer=a.redo)
    elif name == "evaluate":
        from esteira.evaluate import evaluate
        evaluate(p)
    elif name == "graphics":
        from esteira.graphics import plan
        if not a.render_only:
            from esteira.graphics import keywords
            keywords.plan(p, plan.plan(p), refazer=True)  # animated keywords in the gaps between graphics
        plan.render_graphics(p)
    elif name == "assemble":
        from esteira.assemble import assemble
        assemble(p, exportar=not a.no_export)
    elif name == "studio":  # only through `all`: the order to produce everything stands in for the cut and marking gates
        from esteira import studio
        from esteira.description import generate as gerar_descricao
        from esteira.studio import cut
        cut.analyze(p)
        if n := cut.state(p).get("cortadas"):
            raise SystemExit(f"the sound cut clipped {n} word(s): revert the splices around them "
                             "(Studio tab → Cut) and produce through the Studio")
        studio.produce(a.project, sem_portao=True)
        print(f"  description with the source links: {gerar_descricao(p).name}")
    elif name == "thumb":
        from esteira.thumbs import thumbs
        thumbs(p)
    elif name == "export":
        from esteira.assemble import export_manual
        export_manual(p)


def _scene_ids(text):
    if not text:
        return None
    ids = []
    for x in text.split(","):
        ids.append(int(x))
    return ids


def cmd_compact(a):
    # No "▶ stage" line: the output is read by Claude, every line costs tokens.
    from esteira import summary as r
    p = resolve(a.project)
    if a.cmd == "summary":
        r.summary(p, a.scenes, a.no_text)
    elif a.cmd == "words":
        r.words(p, a.start, a.end)
    else:
        r.adjust(p, a.file)


def cmd_parts(a):
    from esteira import clapper
    p = resolve(a.project)
    if not p.roteiro():
        raise SystemExit("the project has no roteiro.txt")
    parts = clapper.of_project(p)
    target = p.caminho("partes.txt")
    target.write_text(clapper.text_to_read(parts))
    print(f"{len(parts)} parts → {target}")


def cmd_all(a):
    from_scratch = getattr(a, "redo", False)
    a.no_export, a.scenes, a.render_only = False, None, False
    from esteira import studio
    # channel with a Studio style: the edit comes from the piece library (per-block direction), not from FilmCraft
    last = ("graphics", "assemble", "thumb")
    if studio.style_default(resolve(a.project)):
        last = ("studio", "thumb")
    for name in ("clean", "scenes", "curate", "fetch", "evaluate", *last):
        # from scratch: cuts and curation are decided again; the fetch keeps good media of scenes that did not change
        a.redo = from_scratch and name in ("clean", "curate")
        try:
            stage(name)(a)
        except Exception as e:
            _diagnose(resolve(a.project), name, e)
            raise


def _diagnose(p, name, error):
    """Error in a stage of `all`: Claude reads the traceback + the end of the log and records cause and action."""
    import traceback

    from esteira.core import status
    from esteira.ai import claude
    from pydantic import BaseModel

    class Diagnosis(BaseModel):
        cause: str
        action: str

    log = "\n".join(f"{e['stage']} {e['kind']} {e['message'][:160]}" for e in status.events(p.pasta)[-25:])
    d = claude.query(f"The stage '{name}' of the video pipeline failed.\n\nTraceback:\n"
                         f"{traceback.format_exc(limit=8)[-2500:]}\n\nLatest events:\n{log}\n\n"
                         "State the likely cause (1 sentence) and the concrete action for the operator "
                         "(1-2 sentences). Write both in Brazilian Portuguese.",
                         Diagnosis, p.cfg, p.ep, f"diagnosis: error in {name}")
    if d:  # only the warning: the stage stays marked as failed in the status
        print(f"  ! diagnosis: {d.cause} → {d.action}")
        events.Stage(p, name).record("warning", f"diagnosis: {d.cause} → {d.action}")


def cmd_status(a):
    from esteira.core import status
    if a.project:
        status.print_status(resolve(a.project).pasta)
        return
    for folder in episodes():
        if (folder / "log" / "events.jsonl").exists():
            status.print_status(folder)


def cmd_log(a):
    from esteira.core import status
    status.print_log(resolve(a.project).pasta, a.stage, a.n, a.errors, a.debug)


def _sources_config():
    import tomllib
    return tomllib.loads((ROOT / "config.toml").read_text())["fontes"]


def cmd_scripts(a):
    from esteira.sources import obsidian
    for r in obsidian.list_all(_sources_config()["vault"], a.channel):
        if not a.status or r["status"] == a.status:
            print(f"{r['canal']:15} {str(r['numero'] or '-') + r['short']:>5} {r['formato']:5} {r['status']:10} {r['titulo'][:66]}")


def _vault_script(target):
    """Path of a vault script: the .md itself or "finlumia:3" (script number 3 of the channel)."""
    from esteira.sources import obsidian
    md = Path(target)
    if md.exists():
        return md
    channel, _, number = target.partition(":")
    found = []
    for r in obsidian.list_all(_sources_config()["vault"], channel):
        if f"{r['numero']}{r['short']}" == number.lstrip("0"):
            found.append(r)
    if len(found) != 1:
        raise SystemExit(f"script not found: {target} (use channel:number or the path of the .md)")
    return Path(found[0]["caminho"])


def cmd_import(a):
    from esteira.sources.importer import run_import
    run_import(_vault_script(a.script), a.audio, a.name, a.camera, a.mode)


def cmd_factcheck(a):
    from esteira import factcheck
    if a.script == "gold-export":
        print(f"  {factcheck.gold_export()} claims → {factcheck.GOLD}")
        return
    if a.script == "gold-score":
        print(f"  {json.dumps(factcheck.gold_score())}")
        return
    md = _vault_script(a.script)
    report = factcheck.run(md)
    if a.annotate:
        factcheck.annotate(md, report)
    print(f"{report['title']}: {json.dumps(report['summary'], ensure_ascii=False)}")
    print(f"report: {factcheck.OUTPUT / (Path(report['script']).stem + '.md')}")
    if report["blocking"]:
        raise SystemExit(f"{report['blocking']} claim(s) without support in the cited sources")


def cmd_policy(a):
    from esteira import policy
    if a.target == "bench":
        print(f"  {json.dumps(policy.bench())}")
        return
    if ":" not in a.target and folder_ep(a.target).is_dir():
        report = policy.check_episode(resolve(a.target))
    else:
        md = _vault_script(a.target)
        report = policy.check_script(md)
        if a.annotate:
            policy.annotate(md, report)
    print(f"{report['name']}: {json.dumps(report['summary'])}")
    print(f"report: {policy.OUTPUT / (report['name'] + '.md')}")
    if report["summary"]["high"]:
        raise SystemExit("high severity policy risk: fix before publishing")


def cmd_audience(a):
    from esteira import audience
    seeds = []
    for seed in a.seeds.split(","):
        if seed.strip():
            seeds.append(seed.strip())
    audience.run(seeds, a.niche or "", a.channel or "")


def cmd_ideas(a):
    from esteira import ideas
    ideas.run(a.audience, a.channel, a.top)


def cmd_commands(a):
    from esteira import voice_commands
    project = resolve(a.project)
    commands = voice_commands.resolve(project)
    if not commands:
        print("  no spoken command (\"IA, ...\") in this recording")
    for command in commands:
        print(voice_commands.describe(command))
    if a.render:
        voice_commands.render(project, commands)


def cmd_scene3d(a):
    from esteira import scene3d
    scene3d.build(a.brief, a.pack or "", a.render, min(90.0, max(2.0, a.seconds)),
                  reference=a.reference or "")


def cmd_scene3d_assets(a):
    from esteira import scene3d_assets
    if a.action == "sync":
        print(f"  {scene3d_assets.sync()} assets in {scene3d_assets.CATALOG}")
        return
    if a.action == "rig":
        print(f"  rigged astronaut: {scene3d_assets.build_rig()}")
        return
    if a.action == "packs":
        cmd_scene3d_packs(a.query)
        return
    for score, slug in scene3d_assets.search(" ".join(a.query), a.kind, top=5):
        print(f"  {score:.2f}  {slug}")


def cmd_blend_study(a):
    from esteira import blend_study
    done, waiting, failed = blend_study.study(a.folder, a.limit)
    print(f"  {done} inspected, {waiting} waiting for free memory, {failed} failed")
    print(f"  knowledge: {blend_study.KNOWLEDGE}")


def cmd_scene3d_packs(words):
    """packs [list] | packs install <name|niche|all>: asset packs (also installed on demand)."""
    from esteira import scene3d_packs
    if len(words) < 2 or words[0] != "install":
        print("  packs: " + ", ".join(scene3d_packs.PACKS))
        for niche, names in scene3d_packs.NICHES.items():
            if niche != "all":
                print(f"  {niche}: " + ", ".join(names))
        print("  install: ./dark scene3d-assets packs install <pack|niche|all>")
        return
    names = scene3d_packs.NICHES.get(words[1], (words[1],))
    for name in names:
        print(f"  {name}: {scene3d_packs.install(name)} items ready")


def cmd_fix(a):
    from esteira import corrections
    corrections.fix(resolve(a.project), a.request, a.dry_run)


def cmd_research(a):
    from esteira import research
    research.build(a.topic, a.hook or "")


def cmd_library(a):
    from esteira import library
    if a.action == "import":
        print(f"  {library.import_projects()} episode media files registered in the library")
    elif a.action == "describe":
        print(f"  {library.describe(a.n)} items described by the local vision model")
    elif a.action == "moments":
        from esteira import moments
        print(f"  {moments.describe_all(a.n)} videos described moment by moment")
    elif a.action == "search":
        for r in library.list_all(" ".join(a.terms), limit=a.n):
            print(f"{r['id']:28} {r['tipo']:6} {r['orientacao']:8} {len(r['usos'])} uses  {', '.join(r['termos'])[:60]}")
    else:
        e = library.call_statistics()
        print(f"  library {library.folder()}: {e['itens']} items ({e['videos']} videos, {e['imagens']} images), "
              f"{e['gb']} GB; {e['descritos']} described; {e['usos']} uses ({e['reusados']} media files used)")
        for k, v in sorted(e["por_provedor"].items()):
            print(f"    {k:20} {v}")


def _print_line(message):
    print(f"  {message}", flush=True)


def _csv(text):
    if not text:
        return None
    return text.split(",")


def cmd_bench(a):
    from esteira import bench
    if a.action == "generate":
        print(f"  answer key: {bench.generate()}")
        return
    if a.action == "run":
        from esteira.ai import llama
        models = _csv(a.models)
        if models is None:
            models = []
            for m in llama.models() or []:
                models.append(m["id"])
        bench.run(models, _csv(a.tasks), a.n, progresso=_print_line)
    print("\n".join(bench.table()))


def cmd_studio(a):
    from esteira import studio
    stages = _csv(a.stages) or studio.STAGES
    intensity = None
    if a.intensity:
        intensity = {}
        for pair in a.intensity.split(","):
            key, value = pair.split("=", 1)
            intensity[key] = value
    studio.produce(a.project, a.style, _csv(a.formats), stages, a.no_gate, intensity)


def cmd_studio_cut(a):
    from esteira.studio import cut
    from esteira.project import Project, folder_ep
    cut.analyze(Project(folder_ep(a.project)))


def cmd_studio_install(a):
    from esteira.studio import engine
    print(f"  {engine.install(_print_line)}")


def cmd_studio_style(a):
    from esteira.studio import identity
    e = identity.propose(a.target, a.niche or "")
    print(f"  style {e.id} v{e.versao}: {e.pele.destaque} · {len(e.exemplos)} examples")


def cmd_studio_factory(a):
    from esteira.studio import factory
    order_id = a.target.removeprefix("fabrica:")
    p = factory.run(order_id, visual=not a.no_vision)
    print(f"  factory {order_id}: {p.situacao} · {len(p.pecas)} piece(s) · {p.descartadas} discarded · US$ {p.gasto_usd:.2f}")


def cmd_studio_piece_preview(a):
    from esteira.studio import piece
    piece_id = a.target
    if ":" in a.target:
        piece_id = a.target.split(":")[1]
    print(f"  preview: {piece.preview(piece_id, a.style, a.format)}")


def cmd_studio_channel_proof(a):
    from esteira.studio import piece
    r = piece.proof_channels(a.styles)
    print(f"  skin proof: {len(r['pecas'])} piece(s) × {len(a.styles)} style(s) · {len(r['problemas'])} problem(s)")
    for x in r["problemas"]:
        print(f"    {x['peca']} · {x['estilo']} · {x['formato']}: {x['erro']}")


def cmd_studio_block(a):
    from esteira import studio
    studio.render_block(a.ep, a.block, a.formats or None)


def cmd_training(a):
    from esteira.studio import training
    if a.action == "export":
        r = training.export()
        counts = []
        for task, x in r["tarefas"].items():
            counts.append(f"{task} {x['treino']}+{x['validacao']}")
        print(f"  training base in {r['pasta']}: " + ", ".join(counts))
    else:
        print(f"  trained model: {training.train(a.base, a.epochs)} (pick it in Options)")


def cmd_dataset(a):
    from esteira.dataset import index
    if a.action == "reindex":
        print(f"  {index.reindex()} records in the index")
        return
    if a.action == "export":
        from esteira.dataset import export
        r = export.export(_csv(a.tasks))
        counts = []
        for task, x in r["tarefas"].items():
            counts.append(f"{task} {x['sft']}+{x['val']} sft, {x.get('prata', 0)} silver, {x.get('reparo', 0)} repair, "
                          f"{x['dpo']} dpo, {x['eval']} eval")
        print(f"  export in {r['pasta']}: " + ", ".join(counts))
        return
    if a.action == "translate":
        from esteira.dataset import translate
        for line in translate.translate_all():
            print(f"  {line}")
        return
    if a.action == "edits":
        from esteira.dataset import edits
        for line in edits.sweep():
            print(f"  {line}")
        return
    if a.action == "train":
        from esteira.dataset import app_training
        m = app_training.train(a.app, a.base, a.epochs, forcar=a.force, silver=a.silver)
        print(f"  adapter {m['nome']} ({m['casos_treino']} cases, loss {m['perda']}); promote: "
              f"./dark dataset promote --app {a.app} --name {m['nome']}")
        return
    if a.action == "promote":
        from esteira.dataset import app_training
        r = app_training.promote(a.app, a.name, a.n)
        print(f"  {r['nome']}: {'PROMOTED' if r['promovido'] else 'not promoted'} · scores {r['notas']}")
        return
    for task, x in index.status().items():
        print(f"  {task:18} {x['total']:5} records · sft {x.get('sft', 0):4}/{x['minimo']:<5} · dpo {x.get('dpo_ruim', 0):4}"
              f" · silver {x.get('prata', 0):4} · pending {x.get('pendente', 0):4}{'  READY' if x['pronta'] else ''}")


def cmd_studio_sample(a):
    from esteira.studio import sample
    sample.generate(a.target)


def cmd_script(a):
    from esteira.scriptwriter import generate
    generate(a.target, a.to)


def cmd_panel(a):
    import uvicorn
    print(f"panel at http://localhost:{a.port}  (Ctrl+C to quit)")
    uvicorn.run("esteira.web.app:app", host=a.host, port=a.port, log_level="warning")


def cmd_open(a):
    from esteira.assemble import open_file
    open_file(resolve(a.project))


LIGHT = {"parts", "status", "log", "summary", "words", "scripts", "panel", "adjust", "import", "open"}  # no slot


def _on_cancel(*_):
    """Cancel in the panel sends SIGTERM: leaves through the normal path (record, trace, slot)."""
    from esteira.core import processes
    processes.cancelled()
    sys.exit(143)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    for name in ("transcribe", "clean", "scenes", "curate", "fetch", "evaluate", "review", "graphics", "frames",
                 "assemble", "thumb", "export"):
        s = sub.add_parser(name)
        s.add_argument("project")
        if name in ("fetch", "review"):
            s.add_argument("--scenes", help="only these scenes, e.g. 3,5,8")
        if name == "frames":
            s.add_argument("--n", type=int, default=8, help="how many frames")
        if name == "fetch":
            s.add_argument("--redo", action="store_true", help="swaps the media for another result")
        if name == "curate":
            s.add_argument("--redo", action="store_true", help="curates again the scenes already curated too")
            s.add_argument("--engine", choices=["local", "claude"],
                           help="claude: does not use the GPU and runs alongside another process (counts toward the [claude] cap)")
        if name == "clean":
            s.add_argument("--redo", action="store_true", help="decides the cuts again (ignores cortes.json)")
        if name == "graphics":
            s.add_argument("--render-only", action="store_true", help="does not replan; only renders graficos.json")
        if name == "assemble":
            s.add_argument("--no-export", action="store_true", help="only saves the .fcproj project")
        s.set_defaults(f=stage(name))

    s = sub.add_parser("open", help="opens projeto.fcproj in FilmCraft for manual editing")
    s.add_argument("project")
    s.set_defaults(f=cmd_open)

    s = sub.add_parser("parts", help="script in numbered parts to record with \"Corte parte N\"")
    s.add_argument("project")
    s.set_defaults(f=cmd_parts)

    s = sub.add_parser("summary", help="plan in one line per scene")
    s.add_argument("project")
    s.add_argument("--scenes", help="only these scenes, e.g. 3,5,8")
    s.add_argument("--no-text", action="store_true", help="omits the spoken text")
    s.set_defaults(f=cmd_compact)

    s = sub.add_parser("words", help="time of each spoken word")
    s.add_argument("project")
    s.add_argument("--from", dest="start", type=float, default=0.0)
    s.add_argument("--to", dest="end", type=float)
    s.set_defaults(f=cmd_compact)

    s = sub.add_parser("adjust", help="applies partial edits (JSON Lines) to plano.json")
    s.add_argument("project")
    s.add_argument("file", nargs="?", help=".jsonl file (default: stdin)")
    s.set_defaults(f=cmd_compact)

    s = sub.add_parser("scripts", help="scripts of the Obsidian vault")
    s.add_argument("channel", nargs="?")
    s.add_argument("--status", help="e.g. rascunho, gravado")
    s.set_defaults(f=cmd_scripts)

    s = sub.add_parser("script", help="writes script(s) of the plan to the vault with the local LLM and open sources")
    s.add_argument("target", help="channel:N (e.g. finlumia:41)")
    s.add_argument("--to", type=int, help="up to video M (batch)")
    s.add_argument("--engine", choices=["local", "claude"],
                   help="claude: writes with Claude (no GPU; runs alongside another process; counts toward the cap)")
    s.set_defaults(f=cmd_script)

    s = sub.add_parser("library", help="downloaded, reusable media (statistics, search, import, describe)")
    s.add_argument("action", nargs="?", default="stats",
                   choices=["stats", "search", "import", "describe", "moments"])
    s.add_argument("terms", nargs="*")
    s.add_argument("--n", type=int, default=20)
    s.set_defaults(f=cmd_library)

    s = sub.add_parser("studio", help="produces the episode video in the Studio (style → map → render → final gate)")
    s.add_argument("project")
    s.add_argument("--style", help="style id (default: the channel's style for the episode mode)")
    s.add_argument("--formats", help="16:9,9:16 (default: the style's)")
    s.add_argument("--stages", help="dirigir,compilar,render,audio,verificar (default: all)")
    s.add_argument("--no-gate", action="store_true", help="does not require the approved cut (test)")
    s.add_argument("--intensity", help="this production only: sfx=alta,motion=baixa,efeitos=media")
    s.set_defaults(f=cmd_studio)

    s = sub.add_parser("studio-cut", help="sound cut of the edited narration (fillers, breaths, pauses) → gate 1")
    s.add_argument("project")
    s.set_defaults(f=cmd_studio_cut)

    s = sub.add_parser("studio-install", help="installs Node, HyperFrames and Chromium of the render engine")
    s.add_argument("target", nargs="?", default="motor")
    s.set_defaults(f=cmd_studio_install)

    s = sub.add_parser("studio-style", help="Flow A: Claude proposes the style identity from the references")
    s.add_argument("target", help="style id")
    s.add_argument("--niche")
    s.add_argument("--engine", choices=["claude"], default="claude")
    s.set_defaults(f=cmd_studio_style)

    s = sub.add_parser("studio-factory", help="piece factory: Claude generates the pieces of the order, the gate checks")
    s.add_argument("target", help="fabrica:<order id>")
    s.add_argument("--no-vision", action="store_true", help="skips the local visual check of the proof frames")
    s.add_argument("--engine", choices=["claude"], default="claude")
    s.set_defaults(f=cmd_studio_factory)

    s = sub.add_parser("studio-piece-preview", help="short MP4 of a library piece in the skin of a style")
    s.add_argument("target", help="peca:<id>")
    s.add_argument("--style", required=True)
    s.add_argument("--format", choices=["16:9", "9:16"])
    s.set_defaults(f=cmd_studio_piece_preview)

    s = sub.add_parser("studio-channel-proof", help="every approved piece in the skin of each style (skin swap)")
    s.add_argument("target", nargs="?", default="acervo")
    s.add_argument("--styles", nargs="+", required=True)
    s.set_defaults(f=cmd_studio_channel_proof)

    s = sub.add_parser("studio-block", help="renders only the changed block: segment → splice into the raw → loudness and preview")
    s.add_argument("ep")
    s.add_argument("--block", type=int, required=True)
    s.add_argument("--formats", nargs="*", choices=["16:9", "9:16"])
    s.set_defaults(f=cmd_studio_block)

    s = sub.add_parser("training", help="approval base → training conversations; trains the LoRA of the local model (GPU)")
    s.add_argument("target", help="queue label (e.g. treino:lora); ignored")
    s.add_argument("action", choices=["export", "train"])
    s.add_argument("--base", default="unsloth/gemma-4-12b-it")
    s.add_argument("--epochs", type=float, default=2.0)
    s.set_defaults(f=cmd_training)

    s = sub.add_parser("dataset", help="Craft Apps dataset: status, reindex, export, translate, edits")
    s.add_argument("action", nargs="?", default="status",
                   choices=["status", "reindex", "export", "translate", "edits", "train", "promote"])
    s.add_argument("--tasks", help="comma-separated tasks (export)")
    s.add_argument("--app", choices=["effectcraft", "filmcraft", "photocraft"])
    s.add_argument("--base", default="unsloth/gemma-4-12b-it")
    s.add_argument("--epochs", type=float, default=2.0)
    s.add_argument("--force", action="store_true", help="trains below the minimum (smoke test)")
    s.add_argument("--silver", action="store_true",
                   help="also trains on gate-verified versions (silver) and repair pairs; they count for the minimum")
    s.add_argument("--name", help="adapter to promote (e.g. fc-v1)")
    s.add_argument("--n", type=int, help="gold cases in the promotion bench")
    s.set_defaults(f=cmd_dataset)

    s = sub.add_parser("studio-sample", help="30 s example of the template in its formats (vertical and horizontal)")
    s.add_argument("target", help="style id or id@version")
    s.set_defaults(f=cmd_studio_sample)

    s = sub.add_parser("bench", help="measures the local models on the Studio tasks (answer key in bancada/)")
    s.add_argument("action", nargs="?", default="show", choices=["show", "generate", "run"])
    s.add_argument("--models", help="comma-separated router ids (default: all)")
    s.add_argument("--tasks", help="intencao,cena,legenda,corte,visao (default: all)")
    s.add_argument("--n", type=int, help="only the first N cases of each task")
    s.set_defaults(f=cmd_bench)

    s = sub.add_parser("import", help="creates the project from a vault script")
    s.add_argument("script", help="channel:number (e.g. finlumia:3) or path of the .md")
    s.add_argument("--audio", help="narration WAV (default: the most likely one in ~/Music/Youtube)")
    s.add_argument("--name", help="project folder name (default: canal-NNN)")
    s.add_argument("--camera", help="camera video (presenter mode; default: the most likely one next to the WAV)")
    s.add_argument("--mode", choices=["dark", "apresentador"], help="default: `modo:` of the script or of the profile")
    s.set_defaults(f=cmd_import)

    s = sub.add_parser("factcheck", help="checks each claim of a script against its cited PDFs")
    s.add_argument("script", help="channel:number, path of the .md, gold-export or gold-score")
    s.add_argument("--annotate", action="store_true", help="writes the findings into the script")
    s.set_defaults(f=cmd_factcheck)

    s = sub.add_parser("policy", help="YouTube policy check of a script or an episode")
    s.add_argument("target", help="episode (finlumia-004), channel:number, .md path or \"bench\"")
    s.add_argument("--annotate", action="store_true", help="writes the findings into the script")
    s.set_defaults(f=cmd_policy)

    s = sub.add_parser("audience", help="demand map: real searches and comments grouped into pains")
    s.add_argument("seeds", help="comma-separated seed terms, e.g. \"reserva de emergência,cdb\"")
    s.add_argument("--niche",
                   help="niche name for the prompts and the report (default: first seed)")
    s.add_argument("--channel", help="also writes the note into the channel folder of the vault")
    s.set_defaults(f=cmd_audience)

    s = sub.add_parser("ideas", help="video ideas from a demand map, ranked by a local judge")
    s.add_argument("audience", help="audience report: slug in cache/audience or path of the .json")
    s.add_argument("--channel", required=True)
    s.add_argument("--top", type=int, default=20)
    s.set_defaults(f=cmd_ideas)

    s = sub.add_parser("scene3d", help="3D explainer animation: storyboard, shots, Blender render")
    s.add_argument("brief", nargs="?", default="",
                   help="what the animation must show (empty with --reference: the LLM invents)")
    s.add_argument("--reference",
                   help="a studied .blend (or report id) whose construction to match")
    s.add_argument("--seconds", type=float, default=8.0, help="length (up to 90 s, ~7.5 s a shot)")
    s.add_argument("--pack", help="research pack slug (cache/research) whose facts it may show")
    s.add_argument("--render", action="store_true", help="render stills, check them and the video")
    s.set_defaults(f=cmd_scene3d)

    s = sub.add_parser("commands", help='spoken "IA, ..." commands: read, time and render them')
    s.add_argument("project")
    s.add_argument("--render", action="store_true", help="make the 3D scenes asked for")
    s.set_defaults(f=cmd_commands)

    s = sub.add_parser("scene3d-assets", help="3D library (Poly Haven, NASA, Smithsonian, packs)")
    s.add_argument("action", choices=["sync", "search", "rig", "packs"])
    s.add_argument("query", nargs="*")
    s.add_argument("--kind", choices=["texture", "hdri", "model"], default="texture")
    s.set_defaults(f=cmd_scene3d_assets)

    s = sub.add_parser("blend-study", help="reference .blend projects → structure reports")
    s.add_argument("folder")
    s.add_argument("--limit", type=int, default=0, help="stop after N new files")
    s.set_defaults(f=cmd_blend_study)

    s = sub.add_parser("fix", help="plain-language correction of the edit (local LLM → adjust)")
    s.add_argument("project")
    s.add_argument("request", help='e.g. "troca a imagem em 2:31 por algo sobre inflação"')
    s.add_argument("--dry-run", action="store_true", help="shows the edits without applying")
    s.set_defaults(f=cmd_fix)

    s = sub.add_parser("research", help="research pack: questions, open papers, grounded findings")
    s.add_argument("topic")
    s.add_argument("--hook")
    s.set_defaults(f=cmd_research)

    s = sub.add_parser("status", help="state of each stage (every project if omitted)")
    s.add_argument("project", nargs="?")
    s.set_defaults(f=cmd_status)

    s = sub.add_parser("log", help="latest events of a project")
    s.add_argument("project")
    s.add_argument("--stage")
    s.add_argument("--n", type=int, default=20)
    s.add_argument("--errors", action="store_true", help="only errors and warnings")
    s.add_argument("--debug", action="store_true", help="includes FilmCraft calls and progress")
    s.set_defaults(f=cmd_log)

    s = sub.add_parser("panel", help="web panel: library, live production, cuts, scenes, costs")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--host", default="127.0.0.1")
    s.set_defaults(f=cmd_panel)

    s = sub.add_parser("all")
    s.add_argument("project")
    s.add_argument("--redo", action="store_true",
                   help="from scratch: retranscribes and decides the cuts again, redoes the curation and every stage")
    s.set_defaults(f=cmd_all)

    a = ap.parse_args()
    if a.cmd in LIGHT or (a.cmd == "library" and a.action in ("stats", "search")) or (a.cmd == "bench" and a.action != "run"):
        return a.f(a)
    # heavy process: registers (Monitor → Processes) and waits for the machine slot (or the Claude one)
    import os
    import signal

    from esteira.core import locks, options, processes
    engine = getattr(a, "engine", None) or options.read()["engine"]
    os.environ["ESTEIRA_ENGINE"] = engine
    if getattr(a, "engine", None):
        os.environ["ESTEIRA_ENGINE_FIXED"] = "1"  # explicit --engine applies to every operation
    if getattr(a, "project", None) and folder_ep(a.project).is_dir():
        os.environ["ESTEIRA_EP"] = a.project
    target = getattr(a, "project", None) or getattr(a, "target", None) or ""
    slot = locks.slot(a.cmd, engine)
    os.environ["ESTEIRA_SLOT"] = slot
    process_id = processes.register(a.cmd, target, sys.argv[2:], slot, engine)
    signal.signal(signal.SIGTERM, _on_cancel)
    locks.acquire(slot, " ".join(sys.argv[1:])[:120], process=process_id)
    try:
        a.f(a)
    except BaseException as e:
        if not (isinstance(e, SystemExit) and e.code in (0, None)):
            processes.failed(e)
        raise


if __name__ == "__main__":
    sys.exit(main())
