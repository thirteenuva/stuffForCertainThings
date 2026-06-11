"""
Monitoring and control state layer for JamiesApp.

Provides real-time progress tracking during DNC operations, persistent
job state for history and resumability, a local web status dashboard,
and a model of the control's believed state.
"""

import json
import logging
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Callable, Dict, Optional, Any

from .config import config, JOBS_DIR, LOGS_DIR

# Industrial logging
logger = logging.getLogger("jamiesapp.monitor")
logger.setLevel(getattr(logging, config.log_level.upper(), logging.INFO))

log_file = LOGS_DIR / f"jamiesapp_{datetime.now().strftime('%Y%m%d')}.log"
file_handler = logging.FileHandler(log_file)
file_handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
logger.addHandler(file_handler)

console = logging.StreamHandler()
console.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
logger.addHandler(console)


class JobState:
    """Persistent state for a job (enables resumability and history)."""

    def __init__(self, job_id: str):
        self.job_id = job_id
        self.file = JOBS_DIR / f"{job_id}.json"
        self.data: Dict[str, Any] = {
            "job_id": job_id,
            "start_time": None,
            "status": "idle",
            "blocks_sent": 0,
            "total_blocks": 0,
            "progress_percent": 0,
            "last_update": None,
            "error": None,
            "program_name": "",
        }
        self.load()

    def load(self):
        if self.file.exists():
            try:
                with open(self.file, "r") as f:
                    self.data.update(json.load(f))
            except Exception:
                pass

    def save(self):
        self.data["last_update"] = datetime.now().isoformat()
        with open(self.file, "w") as f:
            json.dump(self.data, f, indent=2)

    def update(self, **kwargs):
        self.data.update(kwargs)
        self.save()


class StatusServer:
    """Local web server providing a modern, professional status dashboard.
    Accessible from any browser on the shop network (phone, tablet, another PC).
    Supports live updates via polling. Designed for the realities of a memory-limited
    0-Mate M on a small VMC.
    """

    def __init__(self, port: int, get_status: Callable[[], Dict], get_history: Callable[[], list]):
        self.port = port
        self.get_status = get_status
        self.get_history = get_history
        self.server: Optional[HTTPServer] = None
        self.thread: Optional[threading.Thread] = None

    def start(self):
        if self.server:
            return

        class Handler(BaseHTTPRequestHandler):
            def do_GET(s):
                if s.path == "/status":
                    status = self.get_status()
                    s.send_response(200)
                    s.send_header("Content-type", "application/json")
                    s.end_headers()
                    s.wfile.write(json.dumps(status, indent=2).encode())
                elif s.path == "/history":
                    history = self.get_history()
                    s.send_response(200)
                    s.send_header("Content-type", "application/json")
                    s.end_headers()
                    s.wfile.write(json.dumps(history, indent=2).encode())
                elif s.path == "/":
                    # Serve a self-contained modern dashboard with JS polling
                    html = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Mycenter-0 Status Dashboard</title>
    <style>
        :root { --bg: #f4f4f4; --card: #ffffff; --text: #222; --accent: #0066cc; --success: #28a745; --error: #dc3545; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: var(--bg); color: var(--text); margin: 0; padding: 20px; line-height: 1.5; }
        .header { background: var(--accent); color: white; padding: 15px 20px; border-radius: 8px; margin-bottom: 20px; }
        .header h1 { margin: 0; font-size: 1.5rem; }
        .header p { margin: 5px 0 0; opacity: 0.9; font-size: 0.9rem; }
        .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 20px; }
        .card { background: var(--card); border-radius: 8px; padding: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .card h2 { margin-top: 0; font-size: 1.1rem; color: var(--accent); border-bottom: 1px solid #eee; padding-bottom: 8px; }
        .status-value { font-size: 1.8rem; font-weight: 600; margin: 10px 0; }
        .progress { height: 24px; background: #e9ecef; border-radius: 12px; overflow: hidden; margin: 10px 0; }
        .progress-bar { height: 100%; background: var(--accent); transition: width 0.3s ease; text-align: center; color: white; font-size: 0.8rem; line-height: 24px; }
        pre { background: #f8f9fa; padding: 12px; border-radius: 6px; overflow: auto; font-size: 0.85rem; max-height: 200px; }
        .metric { display: flex; justify-content: space-between; margin: 8px 0; }
        .label { color: #666; }
        .value { font-weight: 500; }
        .error { color: var(--error); }
        .success { color: var(--success); }
        .section-title { font-size: 0.9rem; text-transform: uppercase; letter-spacing: 0.5px; color: #666; margin-bottom: 8px; }
        table { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
        th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid #eee; }
        th { color: #666; }
        .refresh { font-size: 0.8rem; color: #666; }
    </style>
</head>
<body>
    <div class="header">
        <h1>Mycenter-0 Status Dashboard</h1>
        <p>Live monitoring for Kitamura Mycenter-0 + FANUC 0-Mate M • Local only (no cloud)</p>
    </div>

    <div class="grid">
        <!-- Current Job -->
        <div class="card">
            <h2>Current Job</h2>
            <div id="current-job">
                <div class="metric"><span class="label">Status</span> <span id="job-status" class="value">-</span></div>
                <div class="metric"><span class="label">Program</span> <span id="job-program" class="value">-</span></div>
                <div class="progress"><div id="progress-bar" class="progress-bar" style="width:0%">0%</div></div>
                <div class="metric"><span class="label">Progress</span> <span id="job-progress" class="value">0 / 0 blocks</span></div>
                <div class="metric"><span class="label">Started</span> <span id="job-started" class="value">-</span></div>
            </div>
            <div id="job-error" class="error" style="display:none; margin-top:10px;"></div>
        </div>

        <!-- Control State Mirror -->
        <div class="card">
            <h2>Control State Mirror</h2>
            <div class="section-title">Live model of what the 0-Mate M believes is happening</div>
            <div id="control-state">
                <div class="metric"><span class="label">Position (X Y Z)</span> <span id="pos" class="value">-</span></div>
                <div class="metric"><span class="label">Active Tool</span> <span id="tool" class="value">-</span></div>
                <div class="metric"><span class="label">Spindle</span> <span id="spindle" class="value">-</span></div>
                <div class="metric"><span class="label">Work Offset</span> <span id="offset" class="value">-</span></div>
                <div class="metric"><span class="label">Last Updated</span> <span id="state-updated" class="value">-</span></div>
            </div>
        </div>

        <!-- Recent History -->
        <div class="card">
            <h2>Recent Job History</h2>
            <table id="history-table">
                <thead><tr><th>Job</th><th>Status</th><th>Progress</th></tr></thead>
                <tbody></tbody>
            </table>
            <p class="refresh">Updates automatically. Full history in app logs.</p>
        </div>
    </div>

    <p style="text-align:center; color:#666; font-size:0.8rem; margin-top:30px;">
        Polling every 3s • Access from phone/tablet on same network • <a href="/status">Raw JSON</a> | <a href="/history">History JSON</a>
    </p>

    <script>
        async function fetchStatus() {
            try {
                const res = await fetch('/status');
                const data = await res.json();
                updateCurrentJob(data);
                updateControlState(data.control_state || data.twin || {});
            } catch(e) { console.error('Status fetch failed', e); }
        }

        async function fetchHistory() {
            try {
                const res = await fetch('/history');
                const history = await res.json();
                updateHistory(history);
            } catch(e) { console.error('History fetch failed', e); }
        }

        function updateCurrentJob(data) {
            const statusEl = document.getElementById('job-status');
            const progEl = document.getElementById('job-program');
            const progressBar = document.getElementById('progress-bar');
            const progressText = document.getElementById('job-progress');
            const startedEl = document.getElementById('job-started');
            const errorEl = document.getElementById('job-error');

            if (data.job_id) {
                statusEl.textContent = (data.status || 'unknown').toUpperCase();
                statusEl.className = 'value ' + (data.status === 'error' ? 'error' : (data.status === 'completed' ? 'success' : ''));
                progEl.textContent = data.program || data.job_id;
                const pct = data.progress || 0;
                progressBar.style.width = pct + '%';
                progressBar.textContent = pct + '%';
                progressText.textContent = (data.blocks_sent || 0) + ' / ' + (data.total_blocks || 0) + ' blocks';
                startedEl.textContent = data.start_time ? new Date(data.start_time).toLocaleTimeString() : '-';
                if (data.error) {
                    errorEl.textContent = 'Error: ' + data.error;
                    errorEl.style.display = 'block';
                } else {
                    errorEl.style.display = 'none';
                }
            } else {
                statusEl.textContent = 'IDLE';
                progEl.textContent = 'No active job';
                progressBar.style.width = '0%';
                progressBar.textContent = '0%';
                progressText.textContent = '-';
                startedEl.textContent = '-';
                errorEl.style.display = 'none';
            }
        }

        function updateControlState(state) {
            if (!state || Object.keys(state).length === 0) return;
            document.getElementById('pos').textContent = 
                (state.current_position ? 
                    `X${(state.current_position.x||0).toFixed(1)} Y${(state.current_position.y||0).toFixed(1)} Z${(state.current_position.z||0).toFixed(1)}` : '-');
            document.getElementById('tool').textContent = state.active_tool || '-';
            document.getElementById('spindle').textContent = state.spindle_on ? 'ON' : 'OFF';
            document.getElementById('offset').textContent = state.work_offset || '-';
            document.getElementById('state-updated').textContent = state.last_update ? new Date(state.last_update).toLocaleTimeString() : '-';
        }

        function updateHistory(history) {
            const tbody = document.querySelector('#history-table tbody');
            if (!tbody) return;
            tbody.innerHTML = '';
            (history || []).slice(0, 6).forEach(job => {
                const row = document.createElement('tr');
                row.innerHTML = `
                    <td>${job.program_name || job.job_id || 'Unknown'}</td>
                    <td class="${job.status === 'error' ? 'error' : ''}">${(job.status || '').toUpperCase()}</td>
                    <td>${job.progress_percent || 0}%</td>
                `;
                tbody.appendChild(row);
            });
        }

        // Initial load + polling
        fetchStatus();
        fetchHistory();
        setInterval(() => { fetchStatus(); fetchHistory(); }, 3000);
    </script>
</body>
</html>"""
                    s.send_response(200)
                    s.send_header("Content-type", "text/html; charset=utf-8")
                    s.end_headers()
                    s.wfile.write(html.encode())
                else:
                    s.send_response(404)
                    s.end_headers()

            def log_message(self, format, *args):
                pass

        self.server = HTTPServer(("", self.port), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        logger.info(f"Status dashboard available at http://<laptop-ip>:{self.port} (enhanced with live polling)")

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server = None


class ControlStateModel:
    """Maintains a model of the control's believed state.
    Updated from blocks sent during drip feed."""

    def __init__(self):
        self.state = {
            "current_position": {"x": 0.0, "y": 0.0, "z": 0.0},
            "active_tool": 1,
            "work_offset": "G54",
            "spindle_on": False,
            "last_known_modal": "G90 G21 G17",
            "memory_usage_estimate": 0,
            "last_update": None,
        }

    def update_from_block(self, block: str):
        block = block.upper().strip()
        if "M03" in block or "M04" in block:
            self.state["spindle_on"] = True
        if "M05" in block:
            self.state["spindle_on"] = False
        if "T" in block and "M06" in block:
            try:
                t = int(''.join(filter(str.isdigit, block.split("T")[1].split()[0])))
                self.state["active_tool"] = t
            except:
                pass
        for axis in ["X", "Y", "Z"]:
            if axis in block:
                try:
                    val = float(''.join(c for c in block.split(axis)[1].split()[0] if c in '-.0123456789'))
                    self.state["current_position"][axis.lower()] = val
                except:
                    pass
        self.state["last_update"] = datetime.now().isoformat()

    def get_state(self) -> Dict:
        return self.state.copy()


class Monitor:
    """Monitors DNC operations, maintains job state, and provides status services."""

    def __init__(self, drip_sender):
        self.drip_sender = drip_sender
        self.current_job: Optional[JobState] = None
        self.state_model = ControlStateModel()
        self.status_server = StatusServer(
            config.web_status_port,
            self.get_status,
            self.get_history
        )
        self._stop_event = threading.Event()
        self._monitor_thread: Optional[threading.Thread] = None

    def start_job(self, program_name: str, total_blocks: int, lines: list):
        job_id = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{program_name.replace(' ', '_')[:30]}"
        self.current_job = JobState(job_id)
        self.current_job.update(
            program_name=program_name,
            status="running",
            start_time=datetime.now().isoformat(),
            total_blocks=total_blocks,
            blocks_sent=0,
            progress_percent=0,
        )

        self.status_server.start()

        self._monitor_thread = threading.Thread(
            target=self._monitor_loop, args=(program_name, lines), daemon=True
        )
        self._monitor_thread.start()

        logger.info(f"Monitoring started for job {job_id}")

    def _monitor_loop(self, program_name: str, lines: list):
        try:
            def progress_callback(sent: int, total: int, status: str):
                if not self.current_job:
                    return
                percent = int((sent / total) * 100) if total else 0
                self.current_job.update(
                    blocks_sent=sent,
                    progress_percent=percent,
                )
                if sent < len(lines):
                    self.state_model.update_from_block(lines[sent-1] if sent > 0 else "")
                logger.info(f"Progress: {sent}/{total} ({percent}%) - {status}")

            success = self.drip_sender.send_lines(
                lines,
                compact=True,
                progress_cb=progress_callback,
            )

            if success and self.current_job:
                self.current_job.update(status="completed", progress_percent=100)
                logger.info(f"Job {self.current_job.job_id} completed successfully.")
            else:
                self._handle_error("Drip feed did not complete successfully.")

        except Exception as e:
            self._handle_error(str(e))
        finally:
            self._stop_event.set()

    def _handle_error(self, error_msg: str):
        if self.current_job:
            self.current_job.update(status="error", error=error_msg)
        logger.error(f"Job error: {error_msg}")

    def stop(self):
        self._stop_event.set()
        if self.drip_sender:
            self.drip_sender.stop()
        if self.current_job:
            self.current_job.update(status="paused")
        logger.info("Monitoring stopped.")

    def get_status(self) -> Dict[str, Any]:
        base = {
            "status": "idle",
            "message": "No active job",
            "control_state": self.state_model.get_state(),
        }
        if self.current_job:
            base.update({
                "job_id": self.current_job.job_id,
                "program": self.current_job.data.get("program_name"),
                "status": self.current_job.data.get("status"),
                "progress": self.current_job.data.get("progress_percent"),
                "blocks_sent": self.current_job.data.get("blocks_sent"),
                "total_blocks": self.current_job.data.get("total_blocks"),
                "start_time": self.current_job.data.get("start_time"),
                "error": self.current_job.data.get("error"),
                "control_state": self.state_model.get_state(),
            })
        return base

    def get_history(self) -> list:
        jobs = []
        for f in sorted(JOBS_DIR.glob("*.json"), reverse=True)[:20]:
            try:
                with open(f) as fh:
                    jobs.append(json.load(fh))
            except:
                pass
        return jobs

    def get_control_state(self):
        return self.state_model


def create_monitor(drip_sender):
    return Monitor(drip_sender)
