import Quickshell
import Quickshell.Io
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

FloatingWindow {
    id: root

    title: "Chromia — Theme Manager"
    implicitWidth: 1160
    implicitHeight: 760
    minimumSize: Qt.size(900, 620)
    color: root.appBackground

    property var themes: []
    property string selectedId: ""
    property string message: "Loading themes…"
    property string errorMessage: ""
    property bool applying: false
    property bool generating: false
    property bool savingGenerated: false
    property bool deletingTheme: false
    property bool themeIdAuto: true
    property bool themeNameAuto: true
    property string selectedWallpaperPath: ""
    property string selectedWallpaperUrl: ""
    property string selectedVariant: "dark"
    property var draftTheme: null

    readonly property var selectedTheme: {
        if (draftTheme)
            return draftTheme
        for (let i = 0; i < themes.length; ++i) {
            if (themes[i].id === selectedId)
                return themes[i]
        }
        return themes.length ? themes[0] : null
    }

    function colorValue(theme, key, fallback) {
        if (!theme || !theme.palette)
            return fallback
        return theme.palette[key] || fallback
    }

    function colorFrom(theme, keys, fallback) {
        if (!theme || !theme.palette)
            return fallback
        for (let i = 0; i < keys.length; ++i) {
            if (theme.palette[keys[i]])
                return theme.palette[keys[i]]
        }
        return fallback
    }

    readonly property color appBackground: colorFrom(selectedTheme, ["background", "base", "polar-night-0"], "#111318")
    readonly property color panelBackground: colorFrom(selectedTheme, ["surface", "surface0", "polar-night-1"], "#191A20")
    readonly property color cardBackground: colorFrom(selectedTheme, ["surface0", "surface1", "polar-night-1"], "#202129")
    readonly property color foregroundColor: colorFrom(selectedTheme, ["text", "foreground", "snow-storm-0"], "#F4F2F7")
    readonly property color mutedColor: colorFrom(selectedTheme, ["muted", "subtext", "overlay", "polar-night-3"], "#96939F")
    readonly property color accentColor: colorFrom(selectedTheme, ["blue", "cyan", "frost-3"], "#B9A8E8")
    readonly property color accentAltColor: colorFrom(selectedTheme, ["mauve", "purple", "aurora-purple"], "#8175AD")
    readonly property color borderColor: colorFrom(selectedTheme, ["surface1", "surface0", "polar-night-2"], "#30313A")

    function loadThemes(data) {
        try {
            themes = JSON.parse(data)
            if (!Array.isArray(themes))
                throw new Error("Theme response is not a list")
            if (!selectedId || !themes.some(theme => theme.id === selectedId)) {
                const active = themes.find(theme => theme.active)
                selectedId = active ? active.id : (themes.length ? themes[0].id : "")
            }
            message = themes.length ? "Choose a theme to preview" : "No themes found"
            errorMessage = ""
        } catch (error) {
            errorMessage = "Could not read themes: " + error
            message = "Theme list unavailable"
        }
    }

    function applySelectedTheme() {
        if (!selectedTheme || applying)
            return
        applying = true
        errorMessage = ""
        applyProcess.exec({
            command: ["chromia", "theme", "apply", selectedTheme.id, "--json"],
            environment: ({
                PATH: Quickshell.env("HOME") + "/.local/bin:" + Quickshell.env("PATH")
            })
        })
    }

    function chooseWallpaper() {
        wallpaperDialog.open()
    }

    function wallpaperTitle() {
        let fileName = selectedWallpaperPath.split("/").pop()
        const extensionAt = fileName.lastIndexOf(".")
        if (extensionAt > 0)
            fileName = fileName.slice(0, extensionAt)
        return fileName.replace(/[-_]+/g, " ").replace(/\b\w/g, letter => letter.toUpperCase())
    }

    function updateVariant(value) {
        selectedVariant = value
        const base = slugFor(wallpaperTitle()) || "wallpaper-theme"
        if (themeIdAuto)
            themeIdField.text = base + "-" + selectedVariant
        if (themeNameAuto)
            themeNameField.text = wallpaperTitle() + " (" + selectedVariant + ")"
        if (selectedWallpaperPath.length > 0)
            createPalettePreview(selectedWallpaperPath)
    }

    function requestDeleteSelectedTheme() {
        if (selectedTheme && selectedTheme.user_theme && !selectedTheme.active)
            deleteThemeDialog.open()
    }

    function deleteSelectedTheme() {
        if (!selectedTheme || !selectedTheme.user_theme || selectedTheme.active || deletingTheme)
            return
        deletingTheme = true
        errorMessage = ""
        deleteThemeProcess.exec({
            command: ["chromia", "theme", "delete", selectedTheme.id, "--json"],
            environment: ({PATH: Quickshell.env("HOME") + "/.local/bin:" + Quickshell.env("PATH")})
        })
    }

    function createPalettePreview(path) {
        selectedWallpaperPath = path
        generating = true
        errorMessage = ""
        wallpaperPaletteProcess.exec({
            command: ["chromia", "theme", "palette-from-wallpaper", path,
                      "--variant", selectedVariant, "--json"],
            environment: ({PATH: Quickshell.env("HOME") + "/.local/bin:" + Quickshell.env("PATH")})
        })
    }

    function slugFor(value) {
        return value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "")
    }

    function saveWallpaperTheme() {
        if (!draftTheme || savingGenerated)
            return
        const slug = slugFor(themeIdField.text)
        if (!slug) {
            errorMessage = "Theme ID must use lowercase Latin letters, numbers and hyphens."
            return
        }
        savingGenerated = true
        errorMessage = ""
        saveGeneratedProcess.exec({
            command: ["chromia", "theme", "create-from-wallpaper", selectedWallpaperPath,
                      "--id", slug, "--name", themeNameField.text.trim(),
                      "--variant", selectedVariant, "--json"],
            environment: ({PATH: Quickshell.env("HOME") + "/.local/bin:" + Quickshell.env("PATH")})
        })
    }

    Process {
        id: themeProcess
        command: ["chromia", "theme", "list", "--json"]
        environment: ({
            PATH: Quickshell.env("HOME") + "/.local/bin:" + Quickshell.env("PATH")
        })
        running: true

        stdout: StdioCollector {
            onStreamFinished: root.loadThemes(this.text)
        }

        stderr: StdioCollector {
            onStreamFinished: {
                if (this.text.trim().length > 0)
                    root.errorMessage = this.text.trim()
            }
        }
    }

    Process {
        id: wallpaperPaletteProcess
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const result = JSON.parse(this.text)
                    if (!root.draftTheme) {
                        const base = root.slugFor(root.wallpaperTitle()) || "wallpaper-theme"
                        themeNameField.text = root.wallpaperTitle() + " (" + root.selectedVariant + ")"
                        themeIdField.text = base + "-" + root.selectedVariant
                        root.themeNameAuto = true
                        root.themeIdAuto = true
                    }
                    const slug = root.slugFor(themeIdField.text) || "wallpaper-theme"
                    root.draftTheme = {
                        id: slug,
                        name: themeNameField.text,
                        description: "Palette generated from the selected wallpaper with Matugen.",
                        variant: root.selectedVariant,
                        palette: result.palette,
                        wallpaper: root.selectedWallpaperPath,
                        wallpaper_url: root.selectedWallpaperUrl,
                        wallpaper_exists: true,
                        active: false
                    }
                    root.errorMessage = ""
                    root.message = "Review the generated palette, then save the theme."
                    wallpaperThemeDialog.open()
                } catch (error) {
                    root.errorMessage = "Could not read Matugen palette: " + error
                }
            }
        }
        stderr: StdioCollector {
            onStreamFinished: {
                if (this.text.trim().length > 0)
                    root.errorMessage = this.text.trim()
            }
        }
        onExited: function(exitCode, exitStatus) {
            root.generating = false
            if (exitCode !== 0 && !root.errorMessage)
                root.errorMessage = "Could not generate a palette. Check that Matugen is installed."
        }
    }

    Process {
        id: saveGeneratedProcess
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const result = JSON.parse(this.text)
                    wallpaperThemeDialog.close()
                    root.draftTheme = null
                    root.selectedId = result.id
                    root.message = "Saved " + result.name + " to your theme library."
                    themeProcess.exec({
                        command: ["chromia", "theme", "list", "--json"],
                        environment: ({PATH: Quickshell.env("HOME") + "/.local/bin:" + Quickshell.env("PATH")})
                    })
                } catch (error) {
                    root.errorMessage = "Theme was created, but its response could not be read: " + error
                }
            }
        }
        stderr: StdioCollector {
            onStreamFinished: {
                if (this.text.trim().length > 0)
                    root.errorMessage = this.text.trim()
            }
        }
        onExited: function(exitCode, exitStatus) {
            root.savingGenerated = false
            if (exitCode !== 0 && !root.errorMessage)
                root.errorMessage = "Could not save the generated theme."
        }
    }

    Process {
        id: deleteThemeProcess
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const result = JSON.parse(this.text)
                    deleteThemeDialog.close()
                    root.selectedId = ""
                    root.message = "Deleted " + result.name + "."
                    themeProcess.exec({
                        command: ["chromia", "theme", "list", "--json"],
                        environment: ({PATH: Quickshell.env("HOME") + "/.local/bin:" + Quickshell.env("PATH")})
                    })
                } catch (error) {
                    root.errorMessage = "Could not read delete response: " + error
                }
            }
        }
        stderr: StdioCollector {
            onStreamFinished: {
                if (this.text.trim().length > 0)
                    root.errorMessage = this.text.trim()
            }
        }
        onExited: function(exitCode, exitStatus) {
            root.deletingTheme = false
            if (exitCode !== 0 && !root.errorMessage)
                root.errorMessage = "Could not delete the selected theme."
        }
    }

    FileDialog {
        id: wallpaperDialog
        title: "Choose a wallpaper"
        nameFilters: ["Images (*.png *.jpg *.jpeg *.webp *.bmp *.avif *.jxl)", "All files (*)"]
        onAccepted: {
            const wallpaperUrl = selectedFile.toString()
            const wallpaperPath = decodeURIComponent(wallpaperUrl.replace(/^file:\/\/(?:localhost)?/, ""))
            root.selectedWallpaperUrl = wallpaperUrl
            root.draftTheme = null
            root.themeIdAuto = true
            root.themeNameAuto = true
            root.createPalettePreview(wallpaperPath)
        }
    }

    Dialog {
        id: deleteThemeDialog
        modal: true
        anchors.centerIn: parent
        title: "Delete theme"
        padding: 18
        background: Rectangle {
            radius: 16
            color: root.panelBackground
            border.color: root.borderColor
        }
        contentItem: ColumnLayout {
            spacing: 14
            Text {
                Layout.fillWidth: true
                text: root.selectedTheme
                    ? "Delete “" + root.selectedTheme.name + "”? Its theme files and bundled wallpaper will be removed."
                    : "Delete this theme?"
                color: root.foregroundColor
                wrapMode: Text.Wrap
                font.pixelSize: 13
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "Cancel"; onClicked: deleteThemeDialog.close() }
                Button {
                    text: root.deletingTheme ? "Deleting…" : "Delete theme"
                    enabled: !root.deletingTheme
                    onClicked: root.deleteSelectedTheme()
                }
            }
        }
    }

    Dialog {
        id: wallpaperThemeDialog
        modal: true
        anchors.centerIn: parent
        width: Math.min(root.width - 48, 720)
        title: "Create theme from wallpaper"
        padding: 18
        background: Rectangle {
            radius: 18
            color: root.panelBackground
            border.color: root.borderColor
        }
        contentItem: ColumnLayout {
            spacing: 14
            Text {
                Layout.fillWidth: true
                text: "Matugen extracted a " + root.selectedVariant + " palette. Name the theme and review its colors before saving."
                color: root.mutedColor
                wrapMode: Text.Wrap
                font.pixelSize: 12
            }
            Text {
                Layout.fillWidth: true
                visible: root.errorMessage.length > 0
                text: root.errorMessage
                color: "#F09A9A"
                wrapMode: Text.Wrap
                font.pixelSize: 11
            }
            TextField {
                id: themeNameField
                Layout.fillWidth: true
                placeholderText: "Theme name"
                color: root.foregroundColor
                placeholderTextColor: root.mutedColor
                selectedTextColor: root.appBackground
                selectionColor: root.accentColor
                background: Rectangle { radius: 9; color: root.cardBackground; border.color: root.borderColor }
                onTextEdited: root.themeNameAuto = false
            }
            TextField {
                id: themeIdField
                Layout.fillWidth: true
                placeholderText: "theme-id"
                color: root.foregroundColor
                placeholderTextColor: root.mutedColor
                selectedTextColor: root.appBackground
                selectionColor: root.accentColor
                background: Rectangle { radius: 9; color: root.cardBackground; border.color: root.borderColor }
                onTextEdited: root.themeIdAuto = false
            }
            ComboBox {
                id: variantSelector
                Layout.fillWidth: true
                model: ["dark", "light"]
                currentIndex: root.selectedVariant === "light" ? 1 : 0
                onActivated: function(index) {
                    root.updateVariant(currentText)
                }
                contentItem: Text {
                    leftPadding: 10
                    text: "Appearance: " + variantSelector.currentText
                    color: root.foregroundColor
                    verticalAlignment: Text.AlignVCenter
                    font.pixelSize: 12
                }
                background: Rectangle { radius: 9; color: root.cardBackground; border.color: root.borderColor }
            }
            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: 138
                spacing: 14
                Image {
                    Layout.preferredWidth: 220
                    Layout.fillHeight: true
                    source: root.draftTheme ? root.draftTheme.wallpaper_url : ""
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    cache: false
                }
                Flow {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 6
                    Repeater {
                        model: root.draftTheme && root.draftTheme.palette ? Object.keys(root.draftTheme.palette) : []
                        Rectangle {
                            required property var modelData
                            width: 94
                            height: 34
                            radius: 8
                            color: root.cardBackground
                            border.color: root.borderColor
                            Row {
                                anchors.fill: parent
                                anchors.margins: 6
                                spacing: 6
                                Rectangle { width: 21; height: 21; radius: 6; color: root.draftTheme.palette[modelData] }
                                Column {
                                    Text { text: modelData; color: root.foregroundColor; font.pixelSize: 8 }
                                    Text { text: root.draftTheme.palette[modelData]; color: root.mutedColor; font.pixelSize: 7 }
                                }
                            }
                        }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "Cancel"; onClicked: { wallpaperThemeDialog.close(); root.draftTheme = null } }
                Button {
                    text: root.savingGenerated ? "Saving…" : "Save theme"
                    enabled: !root.savingGenerated && !root.generating
                    onClicked: root.saveWallpaperTheme()
                }
            }
        }
    }

    Process {
        id: applyProcess
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const result = JSON.parse(this.text)
                    root.message = "Applied " + result.name
                    if (result.needs_setup && result.needs_setup.indexOf("hyprpaper") !== -1
                            && root.selectedTheme && root.selectedTheme.wallpaper)
                        root.message += " · run chromia integration setup hyprpaper for startup persistence"
                    if (result.warnings && result.warnings.length)
                        root.errorMessage = result.warnings.join("\n")
                    themeProcess.exec({
                        command: ["chromia", "theme", "list", "--json"],
                        environment: ({
                            PATH: Quickshell.env("HOME") + "/.local/bin:" + Quickshell.env("PATH")
                        })
                    })
                } catch (error) {
                    root.errorMessage = "Apply returned an unreadable response: " + error
                }
            }
        }

        stderr: StdioCollector {
            onStreamFinished: {
                if (this.text.trim().length > 0)
                    root.errorMessage = this.text.trim()
            }
        }

        onExited: function(exitCode, exitStatus) {
            root.applying = false
            if (exitCode !== 0 && !root.errorMessage)
                root.errorMessage = "Chromia could not apply the selected theme."
        }
    }

    Rectangle {
        anchors.fill: parent
        color: root.appBackground

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 28
            spacing: 22

            RowLayout {
                Layout.fillWidth: true
                spacing: 16

                ColumnLayout {
                    spacing: 3
                    Text {
                        text: "Chromia"
                        color: root.foregroundColor
                        font.pixelSize: 28
                        font.weight: Font.DemiBold
                    }
                    Text {
                        text: "DESKTOP THEME MANAGER"
                        color: root.mutedColor
                        font.pixelSize: 10
                        font.letterSpacing: 1.8
                    }
                }

                Item { Layout.fillWidth: true }

                Rectangle {
                    radius: 12
                    color: root.cardBackground
                    border.color: root.borderColor
                    implicitWidth: wallpaperButton.implicitWidth + 26
                    implicitHeight: 38
                    Text {
                        id: wallpaperButton
                        anchors.centerIn: parent
                        text: root.generating ? "Generating…" : "＋  From wallpaper"
                        color: root.foregroundColor
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                    }
                    MouseArea {
                        anchors.fill: parent
                        enabled: !root.generating && !root.savingGenerated
                        onClicked: root.chooseWallpaper()
                    }
                }

                Rectangle {
                    visible: root.selectedTheme !== null && root.selectedTheme.active
                    radius: 20
                    color: root.panelBackground
                    implicitWidth: activeText.implicitWidth + 24
                    implicitHeight: 34
                    Text {
                        id: activeText
                        anchors.centerIn: parent
                        text: "●  CURRENT THEME"
                        color: root.colorFrom(root.selectedTheme, ["green", "aurora-green"], "#9CD9B4")
                        font.pixelSize: 10
                        font.weight: Font.DemiBold
                        font.letterSpacing: 1
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: root.borderColor
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 22

                Rectangle {
                    Layout.preferredWidth: 270
                    Layout.fillHeight: true
                    radius: 18
                    color: root.panelBackground
                    border.color: root.borderColor

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 18
                        spacing: 14

                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                text: "Theme library"
                                color: root.foregroundColor
                                font.pixelSize: 16
                                font.weight: Font.DemiBold
                            }
                            Item { Layout.fillWidth: true }
                            Text {
                                text: root.themes.length.toString().padStart(2, "0")
                                color: root.mutedColor
                                font.pixelSize: 12
                            }
                        }

                        ListView {
                            id: themeList
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            clip: true
                            spacing: 8
                            model: root.themes

                            delegate: Rectangle {
                                id: themeRow
                                required property var modelData
                                width: ListView.view.width
                                height: 74
                                radius: 13
                                color: root.selectedId === modelData.id ? root.cardBackground : root.panelBackground
                                border.color: root.selectedId === modelData.id ? root.accentAltColor : root.borderColor

                                RowLayout {
                                    anchors.fill: parent
                                    anchors.margins: 12
                                    spacing: 12

                                    Rectangle {
                                        Layout.preferredWidth: 40
                                        Layout.preferredHeight: 40
                                        radius: 12
                                        clip: true
                                        color: root.colorValue(themeRow.modelData, "background",
                                               root.colorValue(themeRow.modelData, "surface",
                                               root.colorValue(themeRow.modelData, "base", "#252630")))
                                border.color: "#22FFFFFF"
                                        Image {
                                            anchors.fill: parent
                                            source: themeRow.modelData.wallpaper_exists ? themeRow.modelData.wallpaper_url : ""
                                            visible: themeRow.modelData.wallpaper_exists
                                            fillMode: Image.PreserveAspectCrop
                                            asynchronous: true
                                        }
                                        Row {
                                            anchors.centerIn: parent
                                            spacing: 3
                                            visible: !themeRow.modelData.wallpaper_exists
                                            Repeater {
                                                model: ["red", "green", "blue"]
                                                Rectangle {
                                                    required property string modelData
                                                    width: 6
                                                    height: 20
                                                    radius: 3
                                                    color: root.colorValue(themeRow.modelData, modelData, "#888888")
                                                }
                                            }
                                        }
                                    }

                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 4
                                        Text {
                                            Layout.fillWidth: true
                                            text: themeRow.modelData.name
                                            color: root.foregroundColor
                                            font.pixelSize: 13
                                            font.weight: Font.Medium
                                            elide: Text.ElideRight
                                        }
                                        Text {
                                            text: themeRow.modelData.variant.toUpperCase() + "  ·  " + themeRow.modelData.id
                                            color: root.mutedColor
                                            font.pixelSize: 10
                                            elide: Text.ElideRight
                                        }
                                    }
                                }

                                MouseArea {
                                    anchors.fill: parent
                                    onClicked: { root.draftTheme = null; root.selectedId = themeRow.modelData.id }
                                }
                            }
                        }

                        Text {
                            Layout.fillWidth: true
                            text: root.errorMessage || root.message
                            color: root.errorMessage ? "#F09A9A" : root.mutedColor
                            font.pixelSize: 11
                            wrapMode: Text.Wrap
                        }
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 16

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        ColumnLayout {
                            spacing: 3
                            Text {
                                text: root.selectedTheme ? root.selectedTheme.name : "Choose a theme"
                                color: root.foregroundColor
                                font.pixelSize: 23
                                font.weight: Font.DemiBold
                            }
                            Text {
                                text: root.selectedTheme ? root.selectedTheme.description : "Select a palette from the library."
                                color: root.mutedColor
                                font.pixelSize: 12
                                elide: Text.ElideRight
                                Layout.maximumWidth: 600
                            }
                        }
                        Item { Layout.fillWidth: true }
                        Rectangle {
                            visible: root.selectedTheme !== null && root.selectedTheme.user_theme
                            radius: 12
                            color: root.cardBackground
                            border.color: root.borderColor
                            implicitWidth: 82
                            implicitHeight: 42
                            opacity: root.selectedTheme && root.selectedTheme.active ? 0.5 : 1
                            Text {
                                anchors.centerIn: parent
                                text: root.deletingTheme ? "Deleting…" : "Delete"
                                color: root.foregroundColor
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                            }
                            MouseArea {
                                anchors.fill: parent
                                enabled: root.selectedTheme && root.selectedTheme.user_theme
                                         && !root.selectedTheme.active && !root.deletingTheme
                                onClicked: root.requestDeleteSelectedTheme()
                            }
                        }
                        Rectangle {
                            visible: root.selectedTheme !== null
                            radius: 12
                            color: root.accentColor
                            implicitWidth: 116
                            implicitHeight: 42
                            opacity: root.applying ? 0.6 : 1
                            Text {
                                anchors.centerIn: parent
                                text: root.applying ? "Applying…" : "Apply theme"
                                color: root.appBackground
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                            }
                            MouseArea {
                                anchors.fill: parent
                                enabled: !root.applying && root.selectedTheme !== null
                                onClicked: root.applySelectedTheme()
                            }
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        radius: 18
                        color: root.panelBackground
                        border.color: root.borderColor

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 18
                            spacing: 13

                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    text: "Desktop preview"
                                    color: root.foregroundColor
                                    font.pixelSize: 14
                                    font.weight: Font.DemiBold
                                }
                                Item { Layout.fillWidth: true }
                                Text {
                                    text: "PREVIEW ONLY"
                                    color: root.mutedColor
                                    font.pixelSize: 9
                                    font.letterSpacing: 1.4
                                }
                            }

                            Rectangle {
                                id: desktopPreview
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                radius: 13
                                clip: true
                                color: root.colorValue(root.selectedTheme, "background",
                                       root.colorValue(root.selectedTheme, "surface",
                                       root.colorValue(root.selectedTheme, "base", "#22232B")))

                                Image {
                                    anchors.fill: parent
                                    source: root.selectedTheme && root.selectedTheme.wallpaper_exists
                                            ? root.selectedTheme.wallpaper_url : ""
                                    visible: root.selectedTheme !== null && root.selectedTheme.wallpaper_exists
                                    fillMode: Image.PreserveAspectCrop
                                    asynchronous: true
                                }

                                Rectangle {
                                    anchors.fill: parent
                                    color: "#48000000"
                                    visible: root.selectedTheme !== null && root.selectedTheme.wallpaper_exists
                                }

                                Rectangle {
                                    width: parent.width * 0.62
                                    height: parent.height * 0.72
                                    radius: width / 2
                                    x: parent.width * 0.22
                                    y: -parent.height * 0.34
                                    color: root.accentColor
                                    opacity: 0.22
                                }
                                Rectangle {
                                    width: parent.width * 0.54
                                    height: parent.height * 0.65
                                    radius: width / 2
                                    x: -parent.width * 0.18
                                    y: parent.height * 0.58
                                    color: root.accentAltColor
                                    opacity: 0.16
                                }

                                Rectangle {
                                    anchors.top: parent.top
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    height: 38
                                    color: root.panelBackground
                                    opacity: 0.96
                                    RowLayout {
                                        anchors.fill: parent
                                        anchors.leftMargin: 15
                                        anchors.rightMargin: 15
                                        spacing: 12
                                        Text {
                                            text: "◈  CHROMIA"
                                            color: root.colorValue(root.selectedTheme, "text", "#D8DEE9")
                                            font.pixelSize: 10
                                            font.weight: Font.DemiBold
                                            font.letterSpacing: 1
                                        }
                                        Row {
                                            spacing: 5
                                            Repeater {
                                                model: ["1", "2", "3", "4"]
                                                Rectangle {
                                                    required property string modelData
                                                    width: 23
                                                    height: 20
                                                    radius: 6
                                                    color: modelData === "1"
                                                        ? root.colorValue(root.selectedTheme, "blue", "#7AA2F7")
                                                    : "#18000000"
                                                    Text {
                                                        anchors.centerIn: parent
                                                        text: modelData
                                                        color: modelData === "1" ? "#15151B"
                                                            : root.colorValue(root.selectedTheme, "text", "#D8DEE9")
                                                        font.pixelSize: 9
                                                    }
                                                }
                                            }
                                        }
                                        Item { Layout.fillWidth: true }
                                        Text {
                                            text: "◉  08:42"
                                            color: root.colorValue(root.selectedTheme, "text", "#D8DEE9")
                                            font.pixelSize: 10
                                        }
                                    }
                                }

                                Rectangle {
                                    anchors.centerIn: parent
                                    width: Math.min(parent.width * 0.68, 560)
                                    height: Math.min(parent.height * 0.62, 220)
                                    radius: 12
                                    color: root.colorValue(root.selectedTheme, "background",
                                           root.colorValue(root.selectedTheme, "surface0", "#1E1F27"))
                                    border.color: root.colorValue(root.selectedTheme, "surface1", "#26FFFFFF")
                                    ColumnLayout {
                                        anchors.fill: parent
                                        anchors.margins: 14
                                        spacing: 8
                                        RowLayout {
                                            Layout.fillWidth: true
                                            Text {
                                                text: "●  ●  ●"
                                                color: root.colorValue(root.selectedTheme, "red", "#F38BA8")
                                                font.pixelSize: 9
                                            }
                                            Item { Layout.fillWidth: true }
                                            Text {
                                                text: "kitty"
                                                color: root.colorValue(root.selectedTheme, "muted", "#8B8995")
                                                font.pixelSize: 9
                                            }
                                        }
                                        Rectangle { Layout.fillWidth: true; height: 1; color: "#18FFFFFF" }
                                        Text {
                                            text: "won@fedora  ~"
                                            color: root.colorValue(root.selectedTheme, "green", "#A6E3A1")
                                            font.family: "monospace"
                                            font.pixelSize: 12
                                        }
                                        Text {
                                            text: "❯ chromia theme apply " + (root.selectedTheme ? root.selectedTheme.id : "nord")
                                            color: root.colorValue(root.selectedTheme, "text", "#CDD6F4")
                                            font.family: "monospace"
                                            font.pixelSize: 12
                                            wrapMode: Text.Wrap
                                        }
                                        Text {
                                            text: "Applied " + (root.selectedTheme ? root.selectedTheme.name : "theme") + "."
                                            color: root.colorValue(root.selectedTheme, "blue", "#89B4FA")
                                            font.family: "monospace"
                                            font.pixelSize: 11
                                        }
                                    }
                                }

                                Rectangle {
                                    anchors.left: parent.left
                                    anchors.bottom: parent.bottom
                                    anchors.margins: 12
                                    radius: 12
                                    color: "#A8111318"
                                    implicitWidth: hintText.implicitWidth + 22
                                    implicitHeight: 28
                                    Text {
                                        id: hintText
                                        anchors.centerIn: parent
                                        text: root.selectedTheme && root.selectedTheme.wallpaper_exists
                                              ? "Wallpaper preview" : "Add a wallpaper path in theme.json"
                                        color: root.foregroundColor
                                        font.pixelSize: 9
                                    }
                                }
                            }

                            Text {
                                Layout.fillWidth: true
                                text: "This preview is a palette mockup. It does not change your desktop until you apply the theme."
                                color: root.mutedColor
                                font.pixelSize: 10
                                wrapMode: Text.Wrap
                            }
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 112
                        radius: 18
                        color: root.panelBackground
                        border.color: root.borderColor

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 15
                            spacing: 9
                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    text: "Palette"
                                    color: root.foregroundColor
                                    font.pixelSize: 13
                                    font.weight: Font.DemiBold
                                }
                                Item { Layout.fillWidth: true }
                                Text {
                                    text: root.selectedTheme ? root.selectedTheme.palette ? Object.keys(root.selectedTheme.palette).length + " colors" : "" : ""
                                    color: root.mutedColor
                                    font.pixelSize: 10
                                }
                            }
                            Flickable {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                contentWidth: paletteFlow.width
                                contentHeight: paletteFlow.height
                                clip: true
                                flickableDirection: Flickable.HorizontalFlick
                                Row {
                                    id: paletteFlow
                                    width: implicitWidth
                                    spacing: 8
                                    Repeater {
                                        model: root.selectedTheme && root.selectedTheme.palette
                                               ? Object.keys(root.selectedTheme.palette) : []
                                        delegate: Rectangle {
                                            required property var modelData
                                            width: 94
                                            height: 42
                                            radius: 9
                                            color: root.cardBackground
                                            border.color: root.borderColor
                                            RowLayout {
                                                anchors.fill: parent
                                                anchors.margins: 7
                                                spacing: 6
                                                Rectangle {
                                                    Layout.preferredWidth: 24
                                                    Layout.preferredHeight: 24
                                                    radius: 7
                                                    color: root.selectedTheme.palette[modelData]
                                                    border.color: "#20FFFFFF"
                                                }
                                                ColumnLayout {
                                                    Layout.fillWidth: true
                                                    spacing: 1
                                                    Text {
                                                        Layout.fillWidth: true
                                                        text: modelData
                                                        color: root.foregroundColor
                                                        font.pixelSize: 8
                                                        elide: Text.ElideRight
                                                    }
                                                    Text {
                                                        text: root.selectedTheme.palette[modelData]
                                                        color: root.mutedColor
                                                        font.pixelSize: 7
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
