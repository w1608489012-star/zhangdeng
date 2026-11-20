"""Static QML regression checks for token-bound private index actions."""
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parents[1]
QML = APP_ROOT / "qml" / "pages" / "PersonalKnowledgePage.qml"


def test_index_authorization_dialog_captures_preview_and_dispatches_each_token():
    source = QML.read_text(encoding="utf-8")
    assert "JSON.parse(JSON.stringify(preview))" in source
    assert "personalKnowledge.indexConfirmation.label" not in source
    for method in (
        "confirmIndexDirectoryAuthorization(token)",
        "confirmIndexBodyConsent(token)",
        "confirmIndexBuild(token)",
        "confirmIndexBodyRevoke(token)",
        "confirmIndexDirectoryRevoke(token)",
        "confirmIndexCleanupRetry(token)",
    ):
        assert method in source


def test_index_mutations_cannot_be_started_from_direct_qml_button_callbacks():
    source = QML.read_text(encoding="utf-8")
    assert "personalKnowledge.startIndexBuild()" not in source
    assert "personalKnowledge.revokeIndexBodyConsent()" not in source
    assert "personalKnowledge.revokeIndexDirectorySearch()" not in source
    assert 'openIndexConfirmation(personalKnowledge.previewIndexBuild(), "build")' in source
    assert 'openIndexConfirmation(personalKnowledge.previewIndexBodyRevoke(), "revoke_body")' in source
    assert 'openIndexConfirmation(personalKnowledge.previewIndexDirectoryRevoke(), "revoke_directory")' in source


def test_leaving_index_tab_invalidates_context_and_failed_switch_restores_selected_directory():
    source = QML.read_text(encoding="utf-8")
    assert "personalKnowledge.setIndexViewActive(active)" in source
    assert "onCurrentIndexChanged: root.syncIndexTab()" in source
    assert "currentIndex = Math.max(0, indexOfValue(personalKnowledge.indexSelectedAlias))" in source
    assert "personalKnowledge.setIndexQuery(text)" in source
