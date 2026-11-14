"""サンプル V2.0 から取り出した data/sample_v2.json を、MSCB の登録データに変える（1回きりの変換）。

出力（以後は、こちらがデータの正。直すときは出力のほうを直す）:
  data/board/board.json        盤（版1）と、版2の更新案（サンプルの「5年後」を盤の更新案に置き換える。DF-04）
  data/battles/battles.json    戦いの定義（対象の灯は 1 か 3 に寄せる。DF-03）
  data/rules/rule_set.json     戦いの数値、称号、導きの線、認定票の判定基準（仮）
  data/rules/wish_rules.json   言葉と道の対応表（AIが使えないときの規則。SP-WS-10）
  data/rules/consent_v1.json   同意の文面（SP-AD-03）
  data/demo/demo.json          実証実験の試験用の利用者・役割・灯（すべて架空）
使い方: python3 scripts/build_data.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
S = json.loads((ROOT / "data" / "sample_v2.json").read_text(encoding="utf-8"))


def dump(rel: str, obj: object) -> None:
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


seeds = S["seeds"]
areas = [{k: a[k] for k in ("id", "name", "alias", "color", "center_deg")} | {"visible": a["era"] == 0} for a in S["areas"]]
fields, crystals, proposal = [], [], []
for f in S["fields"]:
    fields.append({"id": f["id"], "area_id": f["area_id"], "name": f["name"], "sort": f["sort"]})
    for c in f["crystals"]:
        base = {
            "id": c["id"],
            "field_id": f["id"],
            "sort": c["sort"],
            "name": c["name"],
            "learn": c["learn"],
            "deep": c["deep"],
            "origin": "tacit" if c["seed"] else ("era" if c["era"] else "normal"),
        }
        if c["seed"]:
            born = seeds[c["seed"]]["init"] == "born"
            crystals.append(base | {"state": "normal" if born else "dormant", "seed_code": c["seed"]})
        elif c["era"] == 0:
            crystals.append(base | {"state": "normal"})
            if c["fade"] == 1:
                proposal.append(
                    {"kind": "fade", "target": c["id"], "reason": "紙と手書きの記録は、電子の記録に置き換わりつつある。"}
                )
        elif c["era"] == 1:
            proposal.append(
                {
                    "kind": "add",
                    "target": c["id"],
                    "reason": "洋上と環境の仕事が増え、新しい技が求められている。",
                    "payload": {k: base[k] for k in ("field_id", "sort", "name", "learn", "deep")} | {"origin": "era"},
                }
            )
        # era 2（10年後）の結晶は、筋書きを持たないため登録しない（DF-04）
proposal.insert(0, {"kind": "area", "target": "shin", "reason": "洋上・環境の領域を、盤に現す。"})
dump(
    "data/board/board.json",
    {
        "version": 1,
        "note": "はじめの盤（サンプル V2.0 の「いま」）",
        "areas": areas,
        "fields": fields,
        "crystals": crystals,
        "proposal": {
            "note": "版2の案: 洋上・環境の領域を現し、紙の記録の技を風化させる（サンプルの「5年後」）",
            "items": proposal,
        },
    },
)

LIGHT = {"b1": 3, "b2": 3, "b3": 3, "b4": 1, "b5": 1}
battles = []
for b in S["battles"]:
    battles.append(
        {
            "id": b["id"],
            "version": 1,
            "crystal_id": b["sk"],
            "light": LIGHT[b["id"]],
            "foe_name": b["foe"],
            "art": b["art"],
            "intro": b["intro"],
            "hp": b["hp"],
            "tech_ids": b["techs"],
            "ally_label": next(m["name"] for m in S["mentors"] if m["id"] == b["ally"]),
            "stances": [
                {"no": i, "name": s["n"], "omen": s["o"], "weak_ids": s["w"], "damage": s["d"], "why": s["y"]}
                for i, s in enumerate(b["st"])
            ],
        }
    )
dump("data/battles/battles.json", battles)

dump(
    "data/rules/rule_set.json",
    {
        "battle": {
            "start": {"quality": 100, "spirit": 6, "spirit_max": 10, "book": 2, "ally": 1},
            "tech_cost": 3,
            "base": 12,
            "per_light": 6,
            "match_mult": 2,
            "focus": [{"within": 0.07, "mult": 1.5}, {"within": 0.2, "mult": 1.0}],
            "focus_else": 0.7,
            "k": {"match": 0.25, "miss": 1.0, "guard": 0.5, "ally": 0.0},
            "guard_spirit": 3,
            "turn_regen": 2,
            "ally_damage": 60,
            "focus_period_s": 1.3,
        },
        "titles": [[200, "名匠"], [120, "熟練の技師"], [60, "一人前の技師"], [0, "見習い技師"]],
        "wish": {"max_steps": 14, "per_field": 4, "line_delay_s": 0.42},
        "cert_sheet": {
            "battle": {"min_quality": 50, "min_match_ratio": 0.5, "ally_note": "自力で倒したか"},
            "note": "仮の判定基準。AI-08 の下書きを専門者が承認して置き換える",
        },
        "defaults": {"sound": True},
    },
)
dump(
    "data/rules/wish_rules.json",
    [
        {"id": f"g{i + 1}", "sort": i, "keywords": g["kw"], "title": g["title"], "steps": g["steps"]}
        for i, g in enumerate(S["goals"])
    ],
)
dump(
    "data/rules/consent_v1.json",
    {
        "version": 1,
        "body": {
            "title": "技晶盤を使う前に",
            "items": [
                {
                    "head": "使い道",
                    "text": "あなたの学びの記録（灯、戦いの記録、申請）は、学びの道しるべと、技の認定のためだけに使います。",
                },
                {
                    "head": "見られる人",
                    "text": "あなたの灯を見られるのは、あなたと、確認を担当する上司・専門者だけです。経営・WGには、人数の集計だけが見えます。",
                },
                {"head": "人事評価に使わない", "text": "順位づけや人事評価には使いません。"},
                {
                    "head": "AIに渡す内容",
                    "text": "AIには、氏名・社員番号・メールアドレスを渡しません。専攻学科と現場経験も、いまは渡しません。",
                },
            ],
        },
    },
)

mentor_people = [
    {
        "key": m["id"],
        "display_name": m["name"],
        "dept": m["dept"],
        "email": f"{m['id']}@mscb.example.invalid",
        "mentor": {"public": True, "years": m["yrs"], "tags": m["tags"]},
    }
    for m in S["mentors"]
]
init_lights = {c["id"]: c["init"] for f in S["fields"] for c in f["crystals"] if c["init"] and not c["deep"]}
# 戦いの対象の灯が「次にともす灯」になるように、試験用の本人の灯を寄せる（b1/b2: 2つまで、b4/b5: なし）
for cid, lv in (("concrete-4", 2), ("katawaku-3", 2), ("kui-1", 0), ("kozo-5", 0)):
    if lv:
        init_lights[cid] = lv
    else:
        init_lights.pop(cid, None)
dump(
    "data/demo/demo.json",
    {
        "note": "実証実験の試験用。人物・所属・メールアドレスはすべて架空（example.invalid）。本番では使わない",
        "people": [
            {
                "key": "learner",
                "display_name": "朝日 陽向",
                "dept": "工事部（試験）",
                "email": "learner@mscb.example.invalid",
                "roles": ["learner"],
            },
            {
                "key": "m1",
                "display_name": "潮見 匠",
                "dept": "技術部",
                "email": "m1@mscb.example.invalid",
                "roles": ["supervisor", "expert", "admin"],
                "mentor": mentor_people[0]["mentor"],
            },
            {
                "key": "exec",
                "display_name": "高瀬 遥",
                "dept": "経営企画部（試験）",
                "email": "exec@mscb.example.invalid",
                "roles": ["exec"],
            },
            *[p | {"roles": []} for p in mentor_people[1:]],
        ],
        "certifiers": [{"field_id": f, "person": "m1"} for f in ("concrete", "katawaku", "kozo", "kui", "jiban")],
        "supervisors": [{"learner": "learner", "supervisor": "m1"}],
        "initial_lights": {"learner": init_lights},
        "seeds": [
            {
                "code": k,
                "owner": v["owner"],
                "body": v["txt"],
                "source_label": v["src"],
                "status": "crystal" if v["init"] == "born" else "waiting",
            }
            for k, v in seeds.items()
        ],
        "agent": {
            "name": "mscb-worker",
            "client_id": "mscb-worker-dev.access",
            "operations": [
                "cert.read",
                "cert.sheet.write",
                "seed.create",
                "battle_def.draft",
                "board_change.draft",
                "map.read",
                "priority.draft",
                "import.draft",
            ],
        },
        "map_dummy": {c["id"]: {"ex": c["ex"], "lr": c["lr"]} for f in S["fields"] for c in f["crystals"]},
    },
)
print("ok")
