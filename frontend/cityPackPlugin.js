import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = fileURLToPath(new URL("../", import.meta.url));
export const defaultPack = path.join(root, "city_packs", "madurai");

export function readCityPack(pack = defaultPack) {
  const python = path.join(root, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
  return JSON.parse(execFileSync(python, ["-m", "city_packs.loader", "--frontend", "--pack", pack], {
    cwd: root, encoding: "utf8", windowsHide: true,
    env: { ...process.env, RAPIDFUZZ_IMPLEMENTATION: "python", PYTHONDONTWRITEBYTECODE: "1", PYTHONUTF8: "1" },
  }));
}

export default function cityPackPlugin() {
  const id = "virtual:city-pack";
  const resolved = "\0" + id;
  return {
    name: "validated-city-pack",
    resolveId(source) { if (source === id) return resolved; },
    load(source) {
      if (source !== resolved) return;
      const pack = readCityPack();
      for (const name of ["manifest", "localities", "aliases", "landmarks", "projects", "curated_projects", "jurisdiction"])
        this.addWatchFile(path.join(defaultPack, name + ".json"));
      return `export const localities = ${JSON.stringify(pack.localities)};\nexport const mapCenter = ${JSON.stringify(pack.map_center)};`;
    },
    handleHotUpdate({ file, server }) {
      if (!file.startsWith(defaultPack + path.sep)) return;
      readCityPack();
      const mod = server.moduleGraph.getModuleById(resolved);
      if (mod) server.moduleGraph.invalidateModule(mod);
      server.ws.send({ type: "full-reload" });
      return [];
    },
  };
}
