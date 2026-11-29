import QtQuick

Rectangle {
    id: root
    property bool raised: false
    property bool selected: false
    radius: Tokens.panelRadius
    color: raised ? Tokens.surfaceRaised : Tokens.surface
    border.width: selected ? 2 : 1
    border.color: selected ? Tokens.primary : Tokens.border
}
