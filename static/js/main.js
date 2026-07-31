document.addEventListener("DOMContentLoaded", () => {
    // DOM Elements
    const projectSelect = document.getElementById("projectSelect");
    const btnNewProject = document.getElementById("btnNewProject");
    const newProjectBox = document.getElementById("newProjectBox");
    const newProjectInput = document.getElementById("newProjectInput");

    const dropZone = document.getElementById("dropZone");
    const zipFileInput = document.getElementById("zipFile");
    const dropZonePrompt = document.getElementById("dropZonePrompt");
    const fileInfo = document.getElementById("fileInfo");
    const fileNameEl = document.getElementById("fileName");
    const fileSizeEl = document.getElementById("fileSize");
    const btnRemoveFile = document.getElementById("btnRemoveFile");

    const deployForm = document.getElementById("deployForm");
    const btnDeploy = document.getElementById("btnDeploy");
    const btnText = btnDeploy.querySelector(".btn-text");
    const btnSpinner = btnDeploy.querySelector(".btn-spinner");

    const resultPanel = document.getElementById("resultPanel");
    const outcomeCard = document.getElementById("outcomeCard");
    const outcomeIcon = document.getElementById("outcomeIcon");
    const outcomeTitle = document.getElementById("outcomeTitle");
    const outcomeTime = document.getElementById("outcomeTime");
    const outcomeMessage = document.getElementById("outcomeMessage");
    const fingerprintCode = document.getElementById("fingerprintCode");
    const btnCopyHash = document.getElementById("btnCopyHash");
    const s3CountEl = document.getElementById("s3Count");
    const ec2CountEl = document.getElementById("ec2Count");
    const restartLogBox = document.getElementById("restartLogBox");

    const modeText = document.getElementById("modeText");
    const cloudDetails = document.getElementById("cloudDetails");

    const projectTabs = document.getElementById("projectTabs");
    const btnRefreshHistory = document.getElementById("btnRefreshHistory");
    const emptyHistoryState = document.getElementById("emptyHistoryState");
    const timelineList = document.getElementById("timelineList");

    let isCreatingNewProject = false;
    let selectedFile = null;
    let currentActiveProject = null;

    // 1. Load System Config & AWS Status
    async function loadSystemConfig() {
        try {
            const res = await fetch("/api/config");
            const data = await res.json();
            if (data.aws) {
                if (data.aws.mock_mode) {
                    modeText.textContent = "Local Mock Mode";
                    cloudDetails.textContent = "Local S3 / EC2 / SQLite Storage";
                } else {
                    modeText.textContent = "Live AWS Mode";
                    cloudDetails.textContent = `S3: ${data.aws.s3_bucket} | EC2: ${data.aws.ec2_host}`;
                }
            }
        } catch (e) {
            modeText.textContent = "Offline";
            console.error("Config load error:", e);
        }
    }

    // 2. Fetch & Render Projects
    async function loadProjects() {
        try {
            const res = await fetch("/api/projects");
            const data = await res.json();

            // Clear options
            projectSelect.innerHTML = '<option value="" disabled selected>-- Select Existing Project --</option>';

            if (data.success && data.projects.length > 0) {
                renderProjectTabs(data.projects);

                data.projects.forEach(p => {
                    const opt = document.createElement("option");
                    opt.value = p.project_name;
                    opt.textContent = `${p.project_name} (${p.status})`;
                    projectSelect.appendChild(opt);
                });

                // Auto select first project if available
                if (!currentActiveProject && data.projects[0]) {
                    selectProjectTab(data.projects[0].project_name);
                }
            } else {
                projectTabs.innerHTML = '<span class="no-projects-text">No active projects found. Upload a zip to create one!</span>';
            }
        } catch (e) {
            console.error("Failed to load projects:", e);
        }
    }

    // Render Project Tabs in History Section
    function renderProjectTabs(projects) {
        projectTabs.innerHTML = "";
        projects.forEach(p => {
            const tab = document.createElement("div");
            tab.className = `project-tab ${p.project_name === currentActiveProject ? "active" : ""}`;
            tab.textContent = p.project_name;
            tab.addEventListener("click", () => selectProjectTab(p.project_name));
            projectTabs.appendChild(tab);
        });
    }

    // Select Project and Load History
    async function selectProjectTab(projectName) {
        currentActiveProject = projectName;

        // Highlight tab
        document.querySelectorAll(".project-tab").forEach(tab => {
            if (tab.textContent === projectName) {
                tab.classList.add("active");
            } else {
                tab.classList.remove("active");
            }
        });

        // Set select dropdown if not creating new
        if (!isCreatingNewProject) {
            projectSelect.value = projectName;
        }

        await loadProjectHistory(projectName);
    }

    // 3. Load Project History Timeline
    async function loadProjectHistory(projectName) {
        if (!projectName) return;

        try {
            const res = await fetch(`/api/projects/${encodeURIComponent(projectName)}/history`);
            const data = await res.json();

            if (data.success && data.history.length > 0) {
                emptyHistoryState.classList.add("hidden");
                timelineList.classList.remove("hidden");
                timelineList.innerHTML = "";

                data.history.forEach(item => {
                    const timelineItem = document.createElement("div");
                    const statusClass = item.status.toLowerCase();
                    timelineItem.className = `timeline-item ${statusClass}`;

                    const dateStr = new Date(item.timestamp).toLocaleString();

                    timelineItem.innerHTML = `
                        <div class="timeline-dot"></div>
                        <div class="timeline-card">
                            <div class="timeline-header">
                                <span class="timeline-status">${item.status === 'SUCCESS' ? '✅ Deployed' : item.status}</span>
                                <span class="timeline-time">${dateStr}</span>
                            </div>
                            <div class="timeline-hash" title="Folder SHA-256 Fingerprint">
                                <i class="fa-solid fa-fingerprint"></i> ${item.folder_hash}
                            </div>
                            <div class="timeline-metrics">
                                <span><i class="fa-solid fa-cloud"></i> ${item.static_file_count} Static Files</span>
                                <span><i class="fa-solid fa-server"></i> ${item.server_file_count} Server Files</span>
                            </div>
                        </div>
                    `;
                    timelineList.appendChild(timelineItem);
                });
            } else {
                emptyHistoryState.classList.remove("hidden");
                timelineList.classList.add("hidden");
            }
        } catch (e) {
            console.error("History fetch error:", e);
        }
    }

    // 4. Toggle New Project Mode
    btnNewProject.addEventListener("click", () => {
        isCreatingNewProject = !isCreatingNewProject;
        if (isCreatingNewProject) {
            newProjectBox.classList.remove("hidden-box");
            btnNewProject.classList.add("btn-primary");
            btnNewProject.classList.remove("btn-secondary");
            btnNewProject.innerHTML = '<i class="fa-solid fa-xmark"></i> Cancel';
            projectSelect.disabled = true;
            newProjectInput.focus();
        } else {
            newProjectBox.classList.add("hidden-box");
            btnNewProject.classList.remove("btn-primary");
            btnNewProject.classList.add("btn-secondary");
            btnNewProject.innerHTML = '<i class="fa-solid fa-plus"></i> New Project';
            projectSelect.disabled = false;
            newProjectInput.value = "";
        }
        validateForm();
    });

    // 5. File Drag & Drop Handling
    ["dragenter", "dragover"].forEach(eventName => {
        dropZone.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            dropZone.classList.add("dragover");
        });
    });

    ["dragleave", "drop"].forEach(eventName => {
        dropZone.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            dropZone.classList.remove("dragover");
        });
    });

    dropZone.addEventListener("drop", (e) => {
        const dt = e.dataTransfer;
        const files = dt.files;
        if (files && files.length > 0) {
            handleFileSelect(files[0]);
        }
    });

    zipFileInput.addEventListener("change", (e) => {
        if (e.target.files && e.target.files.length > 0) {
            handleFileSelect(e.target.files[0]);
        }
    });

    function handleFileSelect(file) {
        if (!file.name.toLowerCase().endsWith(".zip")) {
            alert("Invalid file format. Please upload a .zip archive.");
            return;
        }

        selectedFile = file;
        fileNameEl.textContent = file.name;
        fileSizeEl.textContent = (file.size / (1024 * 1024)).toFixed(2) + " MB";

        dropZonePrompt.classList.add("hidden");
        fileInfo.classList.remove("hidden");
        validateForm();
    }

    btnRemoveFile.addEventListener("click", (e) => {
        e.stopPropagation();
        selectedFile = null;
        zipFileInput.value = "";
        dropZonePrompt.classList.remove("hidden");
        fileInfo.classList.add("hidden");
        validateForm();
    });

    // Validate Form Completeness
    function validateForm() {
        const hasProject = isCreatingNewProject ? !!newProjectInput.value.trim() : !!projectSelect.value;
        const hasFile = !!selectedFile;
        btnDeploy.disabled = !(hasProject && hasFile);
    }

    projectSelect.addEventListener("change", validateForm);
    newProjectInput.addEventListener("input", validateForm);

    // 6. Copy Fingerprint Hash
    btnCopyHash.addEventListener("click", () => {
        const hashText = fingerprintCode.textContent;
        navigator.clipboard.writeText(hashText);
        btnCopyHash.innerHTML = '<i class="fa-solid fa-check"></i>';
        setTimeout(() => {
            btnCopyHash.innerHTML = '<i class="fa-regular fa-copy"></i>';
        }, 2000);
    });

    // 7. Handle Deployment Form Submit
    deployForm.addEventListener("submit", async (e) => {
        e.preventDefault();

        const projectName = isCreatingNewProject 
            ? newProjectInput.value.trim() 
            : projectSelect.value;

        if (!projectName || !selectedFile) return;

        // UI Loading State
        btnDeploy.disabled = true;
        btnText.classList.add("hidden");
        btnSpinner.classList.remove("hidden");
        resultPanel.classList.add("hidden");

        const formData = new FormData();
        formData.append("project_name", projectName);
        formData.append("zip_file", selectedFile);

        try {
            const res = await fetch("/api/deploy", {
                method: "POST",
                body: formData
            });

            const data = await res.json();
            displayOutcome(data, projectName);

            // Refresh project list and timeline
            await loadProjects();
            selectProjectTab(projectName);

        } catch (err) {
            displayOutcome({
                outcome: "FAILED",
                message: "Network error or server unavailable: " + err.message
            }, projectName);
        } finally {
            btnDeploy.disabled = false;
            btnText.classList.remove("hidden");
            btnSpinner.classList.add("hidden");
        }
    });

    // Display Deployment Result Card Outcome (FR-18)
    function displayOutcome(data, projectName) {
        resultPanel.classList.remove("hidden");
        outcomeCard.className = "outcome-card";

        const nowStr = new Date().toLocaleTimeString();
        outcomeTime.textContent = nowStr;
        outcomeMessage.textContent = data.message;

        if (data.outcome === "SUCCESS") {
            outcomeCard.classList.add("outcome-success");
            outcomeIcon.className = "fa-solid fa-circle-check";
            outcomeTitle.textContent = `✅ Deployed Successfully (${projectName})`;

            fingerprintCode.textContent = data.fingerprint || "N/A";
            s3CountEl.textContent = `${data.static_file_count || 0} files`;
            ec2CountEl.textContent = `${data.server_file_count || 0} files`;
            restartLogBox.textContent = data.restart_log || "Command executed.";

        } else if (data.outcome === "SKIPPED") {
            outcomeCard.classList.add("outcome-skipped");
            outcomeIcon.className = "fa-solid fa-forward";
            outcomeTitle.textContent = `⏭ Skipped - No Changes Detected (${projectName})`;

            fingerprintCode.textContent = data.fingerprint || "N/A";
            s3CountEl.textContent = `${data.prior_deployment?.static_file_count || 0} files (unchanged)`;
            ec2CountEl.textContent = `${data.prior_deployment?.server_file_count || 0} files (unchanged)`;
            restartLogBox.textContent = "Deployment skipped: Fingerprint matches prior deployment record.";

        } else {
            outcomeCard.classList.add("outcome-failed");
            outcomeIcon.className = "fa-solid fa-triangle-exclamation";
            outcomeTitle.textContent = `❌ Deployment Failed (${projectName})`;

            fingerprintCode.textContent = "N/A (Failed prior to hashing/deployment)";
            s3CountEl.textContent = "0 files";
            ec2CountEl.textContent = "0 files";
            restartLogBox.textContent = data.message;
        }

        resultPanel.scrollIntoView({ behavior: "smooth" });
    }

    btnRefreshHistory.addEventListener("click", () => {
        loadProjects();
        if (currentActiveProject) {
            loadProjectHistory(currentActiveProject);
        }
    });

    // Initialize Page
    loadSystemConfig();
    loadProjects();
});
