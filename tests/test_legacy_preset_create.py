"""旧プリセット保存APIでの誤上書きと競合を検証する。"""

from concurrent.futures import ThreadPoolExecutor

import test_preset_editor as common
from test_preset_editor import EDITOR, create, draft, get, match

client = common.client
bundled = common.bundled


def test_legacy_save_does_not_overwrite_editor_create(client, bundled):
    """旧APIから既存IDへ保存しても元の内容・版・タグを維持する。"""
    original = create(client, bundled, "legacy-existing")
    response = client.post(
        "/api/presets/legacy-existing",
        json=draft(bundled, "意図しない上書き")["spec"],
    )
    assert response.status_code == 409
    assert get(client, f"{EDITOR}/legacy-existing") == original


def test_legacy_and_editor_create_only_one_preset(client, bundled):
    """旧・新APIが同時に同じIDを選んでも、保存は片方だけ成功する。"""
    identity = "race-legacy-editor"
    legacy = draft(bundled, "互換APIで登録")["spec"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(client.post, f"/api/presets/{identity}", json=legacy)
        second = pool.submit(
            client.post, EDITOR, json={"id": identity, **draft(bundled, "編集APIで登録")}
        )
        responses = [first.result(), second.result()]

    assert sorted(response.status_code for response in responses) in ([200, 409], [201, 409])
    winner = next(response.json() for response in responses if response.status_code != 409)
    saved = get(client, f"{EDITOR}/{identity}")
    assert saved["spec"] == winner["spec"]
    assert saved["updated_at"]
    assert saved["source"] == "user"
    if responses[0].status_code == 200:
        assert set(winner) == {"id", "spec"}


def test_same_values_in_new_revision_invalidate_older_save(client, bundled):
    """表示内容が同一でも保存日時が変われば古い版を拒否する。"""
    original = create(client, bundled, "same-content-revision")
    path = f"{EDITOR}/{original['id']}"
    payload = {"spec": original["spec"], "tags": original["tags"]}
    update = client.put(path, json=payload, headers=match(original))
    assert update.status_code == 200
    assert update.json()["spec"] == original["spec"]
    assert update.json()["updated_at"] != original["updated_at"]
    assert update.json()["revision"] != original["revision"]
    assert client.put(path, json=payload, headers=match(original)).status_code == 412
