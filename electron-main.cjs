const { app, BrowserWindow, dialog, ipcMain } = require("electron");
const { spawn } = require("child_process");
const path = require("path");
const http = require("http");
const {
    getDevelopmentPythonPath,
    prependToPath,
} = require("./backend-launcher.cjs");
const { registerFolderPicker } = require("./folder-picker.cjs");

let mainWindow = null;
let backendProcess = null;
let backendStartedByUs = false;

const isPackaged = app.isPackaged;

registerFolderPicker(ipcMain, dialog, () => mainWindow);

/*
 * ============================================================
 * SINGLE ELECTRON INSTANCE
 * ============================================================
 */

const gotSingleInstanceLock = app.requestSingleInstanceLock();

if (!gotSingleInstanceLock) {
    app.quit();
} else {
    app.on("second-instance", () => {
        if (mainWindow) {
            if (mainWindow.isMinimized()) {
                mainWindow.restore();
            }

            mainWindow.show();
            mainWindow.focus();
        }
    });
}


/*
 * ============================================================
 * CHECK BACKEND
 * ============================================================
 */

function checkBackend() {
    return new Promise((resolve) => {
        const request = http.get(
            "http://127.0.0.1:8765/api/health",
            (response) => {
                response.resume();

                resolve(response.statusCode === 200);
            }
        );

        request.on("error", () => {
            resolve(false);
        });

        request.setTimeout(1000, () => {
            request.destroy();
            resolve(false);
        });
    });
}


/*
 * ============================================================
 * START BACKEND
 * ============================================================
 */

function spawnBackend() {
    if (backendProcess) {
        console.log("Backend process already exists.");
        return;
    }

    if (!isPackaged) {
        const pythonPath = getDevelopmentPythonPath(__dirname);

        const backendScript = path.join(
            __dirname,
            "backend.py"
        );

        const runtimePath = path.join(
            __dirname,
            "runtime"
        );

        const env = {
            ...process.env,
            PATH: prependToPath(runtimePath, process.env.PATH),
        };

        console.log("Starting development backend...");
        console.log("Python:", pythonPath);
        console.log("Backend:", backendScript);

        backendProcess = spawn(
            pythonPath,
            [backendScript],
            {
                cwd: __dirname,
                windowsHide: true,
                stdio: "ignore",
                env,
            }
        );
    } else {
        const backendPath = path.join(
            process.resourcesPath,
            "backend",
            "GameMusicManagerBackend.exe"
        );

        console.log("Starting packaged backend...");
        console.log("Backend:", backendPath);

        backendProcess = spawn(
            backendPath,
            [],
            {
                cwd: path.dirname(backendPath),
                windowsHide: true,
                stdio: "ignore",
            }
        );
    }

    backendStartedByUs = true;

    backendProcess.on("error", (error) => {
        console.error(
            "Backend process error:",
            error
        );
    });

    backendProcess.on("exit", (code, signal) => {
        console.log(
            `Backend exited. Code=${code}, Signal=${signal}`
        );

        backendProcess = null;
    });
}


/*
 * ============================================================
 * START OR REUSE BACKEND
 * ============================================================
 */

async function startBackend() {
    /*
     * If THIS Electron instance already created a backend,
     * never create another one.
     */
    if (backendProcess) {
        console.log(
            "This Electron instance already owns a backend."
        );

        return;
    }

    /*
     * Check whether a backend is already available.
     */
    const alreadyRunning = await checkBackend();

    if (alreadyRunning) {
        console.log(
            "Backend already running on port 8765."
        );

        /*
         * We did not create this backend, so we must NOT
         * kill it when Electron exits.
         */
        backendStartedByUs = false;

        return;
    }

    /*
     * No backend found → create exactly one.
     */
    spawnBackend();
}


/*
 * ============================================================
 * WAIT FOR BACKEND
 * ============================================================
 */

function waitForBackend() {
    return new Promise((resolve, reject) => {
        const startTime = Date.now();

        function check() {
            const request = http.get(
                "http://127.0.0.1:8765/api/health",
                (response) => {
                    response.resume();

                    if (response.statusCode === 200) {
                        console.log(
                            "Backend is ready."
                        );

                        resolve();
                    } else {
                        retry();
                    }
                }
            );

            request.on("error", retry);

            request.setTimeout(1000, () => {
                request.destroy();
                retry();
            });
        }

        function retry() {
            if (Date.now() - startTime > 30000) {
                reject(
                    new Error(
                        "Game Music Manager backend did not start within 30 seconds."
                    )
                );

                return;
            }

            setTimeout(check, 300);
        }

        check();
    });
}


/*
 * ============================================================
 * CREATE WINDOW
 * ============================================================
 */

async function createWindow() {
    mainWindow = new BrowserWindow({
        width: 1250,
        height: 800,

        minWidth: 1050,
        minHeight: 700,

        backgroundColor: "#0f1012",

        webPreferences: {
            contextIsolation: true,
            nodeIntegration: false,
            preload: path.join(__dirname, "preload.cjs"),
        },

        show: false,
    });

    mainWindow.removeMenu();

    const frontendPath = isPackaged
        ? path.join(
            process.resourcesPath,
            "frontend",
            "dist",
            "index.html"
        )
        : path.join(
            __dirname,
            "frontend",
            "dist",
            "index.html"
        );

    console.log(
        "Loading frontend:",
        frontendPath
    );

    await mainWindow.loadFile(frontendPath);

    /*
     * Development only.
     */
    if (!isPackaged) {
        mainWindow.webContents.openDevTools({
            mode: "detach",
        });
    }

    mainWindow.once(
        "ready-to-show",
        () => {
            mainWindow.show();
        }
    );

    mainWindow.on(
        "closed",
        () => {
            mainWindow = null;
        }
    );
}


/*
 * ============================================================
 * ELECTRON STARTUP
 * ============================================================
 */

if (gotSingleInstanceLock) {
    app.whenReady().then(async () => {
        try {
            console.log(
                "======================================"
            );

            console.log(
                "GAME MUSIC MANAGER STARTING"
            );

            console.log(
                "======================================"
            );

            /*
             * Start exactly one backend.
             */
            await startBackend();

            /*
             * Do not load frontend until backend is ready.
             */
            await waitForBackend();

            /*
             * Now load frontend.
             */
            await createWindow();

        } catch (error) {
            console.error(
                "Application startup failed:",
                error
            );

            dialog.showErrorBox(
                "Game Music Manager",
                `The application could not start.\n\n${error.message}`
            );

            app.quit();
        }
    });


    /*
     * ========================================================
     * CLOSE ELECTRON
     * ========================================================
     */

    app.on(
        "window-all-closed",
        () => {
            if (process.platform !== "darwin") {
                app.quit();
            }
        }
    );


    /*
     * ========================================================
     * CLEANUP BACKEND
     * ========================================================
     */

    app.on(
        "before-quit",
        () => {
            console.log(
                "Electron shutting down..."
            );

            /*
             * Only kill a backend that THIS Electron
             * instance actually started.
             */
            if (
                backendStartedByUs &&
                backendProcess &&
                !backendProcess.killed
            ) {
                console.log(
                    "Stopping backend..."
                );

                backendProcess.kill();

                backendProcess = null;
                backendStartedByUs = false;
            }
        }
    );
}
