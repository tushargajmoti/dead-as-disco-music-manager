async function chooseDirectory(dialog, browserWindow) {
    const result = await dialog.showOpenDialog(browserWindow, {
        title: "Select the game's ImportedSongs folder",
        properties: ["openDirectory", "createDirectory"],
    });

    return result.canceled ? null : result.filePaths[0] || null;
}

function registerFolderPicker(ipcMain, dialog, getBrowserWindow) {
    ipcMain.handle("dialog:choose-directory", () => (
        chooseDirectory(dialog, getBrowserWindow())
    ));
}

module.exports = { chooseDirectory, registerFolderPicker };
