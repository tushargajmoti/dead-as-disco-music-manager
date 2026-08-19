const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("gameMusicManager", {
    chooseDirectory: () => ipcRenderer.invoke("dialog:choose-directory"),
});
