import fs from "node:fs";
import net from "node:net";
import path from "node:path";
import process from "node:process";

const ROOT_DIR = process.cwd();
const VENV_PYTHON = path.join(ROOT_DIR, ".venv", "Scripts", "python.exe");
const FRONTEND_NODE_MODULES = path.join(ROOT_DIR, "frontend", "node_modules");

function checkEnvironment() {
  let ok = true;

  if (!fs.existsSync(VENV_PYTHON)) {
    console.error(
      "[predev] Python virtual environment not found at .venv\\Scripts\\python.exe."
    );
    console.error("Run the following commands from the project root to set it up:");
    console.error("  python -m venv .venv");
    console.error("  .\\.venv\\Scripts\\pip.exe install -r backend/requirements.txt");
    ok = false;
  }

  if (!fs.existsSync(FRONTEND_NODE_MODULES)) {
    console.error("[predev] Frontend dependencies not found at frontend\\node_modules.");
    console.error("Run the following command from the project root to install them:");
    console.error("  npm run install:all");
    ok = false;
  }

  if (!ok) {
    process.exit(1);
  }
}

function checkPortOnHost(port, host) {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.unref();

    server.once("error", (err) => {
      if (err.code === "EAFNOSUPPORT" || err.code === "EADDRNOTAVAIL") {
        // Host address family (e.g. IPv6 ::1) not configured on this machine.
        resolve({ free: true });
      } else {
        resolve({ free: false, code: err.code || "BUSY" });
      }
    });

    server.once("listening", () => {
      server.close(() => resolve({ free: true }));
    });

    server.listen({ port, host, exclusive: true });
  });
}

async function main() {
  checkEnvironment();

  const checks = [
    { port: 8001, service: "backend", hosts: ["127.0.0.1"] },
    { port: 5173, service: "frontend", hosts: ["127.0.0.1", "::1"] },
  ];

  const busy = [];
  for (const item of checks) {
    for (const host of item.hosts) {
      const result = await checkPortOnHost(item.port, host);
      if (!result.free) {
        busy.push({ port: item.port, service: item.service, host, code: result.code });
        break;
      }
    }
  }

  if (busy.length > 0) {
    for (const item of busy) {
      console.error(
        `[predev] Port ${item.port} (${item.service}) is already in use on ${item.host} (${item.code}).`
      );
      console.error("Inspect the process holding the port (do not kill blindly):");
      console.error(`  netstat -ano | findstr :${item.port}`);
      console.error("  Get-Process -Id <PID> | Select-Object Id, ProcessName, Path");
    }
    process.exit(1);
  }

  console.log("Ports 8001 and 5173 are free.");
}

main();
