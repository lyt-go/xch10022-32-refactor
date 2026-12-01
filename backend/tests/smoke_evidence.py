"""R6 证据读取端到端冒烟脚本：通过 HTTP 走完全部需求场景。"""
from __future__ import annotations

import json
import os
import urllib.request

BASE = os.environ.get(
    "EVIDENCE_BASE_URL", "http://127.0.0.1:8011/api/evidence"
)


def call(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())


def show(title, obj):
    print(f"--- {title}")
    print(json.dumps(obj, ensure_ascii=False, indent=2))


# 1. 旧方式查询整本图册：普通行、旧图号排序。
figures = call("GET", "/figures")
assert figures["图号排序"] == ["R3", "R6", "R9"], figures["图号排序"]
assert {"图号", "稿号", "绘图比例", "出处", "原稿解释"} <= set(figures["档案行"][0])
assert "R9" in figures["并存版本图号"]
show("1 整本图册（旧排序/普通行）", figures)

# 2. 遗迹按自己的行出具发表结果，旧回执保持原图 1:50。
features = call("GET", "/features")
old = next(r for r in features["items"] if r["遗迹编号"] == "FEAT-OLD")
assert old["回执"]["绘图比例"] == "1:50" and old["回执"]["稿号"] == "G1"
show("2 遗迹行（FEAT-OLD 旧回执仍按原图）", old)

# 3. 已发表旧回执复核：重新查询不改写为未采用的 G2。
receipt = call("GET", "/features/FEAT-OLD/receipt")
assert receipt["回执"]["稿号"] == "G1"
show("3 旧回执复核（仍为 G1/1:50）", receipt)

# 4. 同一次阅读碰两版：读归档旧稿再读新版，混版可识别，每条交付各自同版。
s = call("POST", "/sessions", {})["阅读凭据"]
r_old = call("POST", f"/sessions/{s}/figures/R9/manuscript", {"稿号": "G1"})
r_new = call("POST", f"/sessions/{s}/figures/R9/read", {})
assert r_old["证据"]["绘图比例"] == "1:50"
assert r_new["证据"]["绘图比例"] == "1:25"
assert r_new["混版"] is True and r_new["混版图号"] == ["R9"]
show("4 同次阅读混版识别（R9 G1/G2）", {"凭据": s, "混版图号": r_new["混版图号"]})

# 5. 发表校验：旧引用仍有资格（归档稿可读）。
check_old = call("POST", "/features/FEAT-OLD/validate", {"阅读凭据": s})
assert check_old["校验"]["合格"] is True
show("5a 旧引用校验：仍有资格", check_old)

# 6. 在途请求 FEAT-FLY 指向旧稿 G1，新版下需要重新读图。
check_fly = call("POST", "/features/FEAT-FLY/validate", {"阅读凭据": s})
assert check_fly["校验"]["合格"] is False
assert "重新读图" in check_fly["校验"]["结论"]
show("5b 在途请求校验：需重新读图", check_fly)

# 7. 另一本已归档旧稿仍可读取（R9/G1 归档稿）。
archived = call("GET", "/figures/R9")
assert any(v["稿号"] == "G1" and v["已归档"] for v in archived["全部稿号"])
show("6 已归档旧稿仍可读", archived["全部稿号"])

# 8. R6 编排：先读图号（1:20/G1）、推新版（1:10/G2）、再读比例并发表。
r6 = call("POST", "/r6/FEAT-R6/publish", {
    "新版": {
        "稿号": "G2", "绘图比例": "1:10",
        "出处": "图册甲/R6/G2", "原稿解释": "R6 新版（1:10）修订边界",
    }
})
res = r6["result"]
assert res["替换发生"] is True
assert res["旧稿号"] == "G1" and res["新版稿号"] == "G2"
assert res["新版比例"] == "1:10"
assert [row["稿号"] for row in res["证据行"]] == ["G1", "G2"]
assert [row["绘图比例"] for row in res["证据行"]] == ["1:20", "1:10"]
assert len({row["阅读凭据"] for row in res["证据行"]}) == 1
assert res["回执"]["稿号"] == "G2" and res["回执"]["绘图比例"] == "1:10"
show("7 R6 先读-推新版-读比例-发表", res)

# 9. R6 发表后旧稿归档但仍可读；重复发表被拒。
fig_r6 = call("GET", "/figures/R6")
assert any(v["稿号"] == "G1" and v["已归档"] for v in fig_r6["全部稿号"])
try:
    s2 = call("POST", "/sessions", {})["阅读凭据"]
    call("POST", f"/sessions/{s2}/figures/R6/read", {})
    call("POST", "/features/FEAT-R6/publish", {"阅读凭据": s2})
    raise AssertionError("重复发表应当被拒绝")
except urllib.error.HTTPError as exc:
    assert exc.code == 409
    show("8 重复发表被拒（旧回执不变）", json.loads(exc.read()))

# 10. 按旧方式整本检查：混版、旧回执可复核、待校验遗迹去向。
review = call("POST", "/archive-review", {})
assert review["图号排序"] == ["R3", "R6", "R9"]
assert review["同次阅读混版"] is True
assert set(review["混版图号"]) == {"R6", "R9"}
# 预置 RCP-0001 与新发表 RCP-0002 各自唯一，且所依稿号都仍可读。
assert review["可复核旧回执"] == ["RCP-0001", "RCP-0002"], review["可复核旧回执"]
pending = {r["遗迹编号"]: r for r in review["待校验遗迹"]}
assert pending["FEAT-FLY"]["状态"] == "需重新读图"
assert "FEAT-R6" not in pending  # 已发表，不再待校验
show("9 整本档案检查", review)

print("\n全部端到端断言通过。")
