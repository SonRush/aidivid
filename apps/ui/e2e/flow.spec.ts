import { type ChildProcess, spawn, spawnSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import AxeBuilder from "@axe-core/playwright";
import { type Page, expect, test } from "@playwright/test";

const repo = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..", "..");
let server: ChildProcess;
let url = "";
let work = "";
let video = "";

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}

test.beforeAll(async () => {
  work = mkdtempSync(join(tmpdir(), "aidivid-e2e-"));
  video = join(work, "clip.mp4");
  const ffmpeg = process.env.AIDIVID_FFMPEG || "ffmpeg";
  const made = spawnSync(
    ffmpeg,
    ["-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=2",
     "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:v", "libx264",
     "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", video],
    { encoding: "utf8" },
  );
  if (made.status !== 0) throw new Error(`ffmpeg falló: ${made.stderr}`);

  server = spawn("uv", ["run", "--project", repo, "--frozen", "aidivid", "run", "--no-browser"], {
    cwd: repo,
    env: { ...process.env, AIDIVID_LOG_DIR: join(work, "logs") },
  });
  url = await new Promise<string>((ok, fail) => {
    const timer = setTimeout(() => fail(new Error("el servidor no arrancó")), 30_000);
    server.stdout?.on("data", (chunk: Buffer) => {
      const match = /http:\/\/127\.0\.0\.1:\d+\/#token=\S+/.exec(chunk.toString());
      if (match) {
        clearTimeout(timer);
        ok(match[0]);
      }
    });
    server.on("exit", () => fail(new Error("el servidor terminó antes de tiempo")));
  });
});

test.afterAll(() => {
  if (server?.pid) {
    // `uv run` lanza al servidor como proceso hijo: hay que cerrar todo el árbol.
    if (process.platform === "win32") spawnSync("taskkill", ["/pid", String(server.pid), "/T", "/F"]);
    else server.kill();
  }
  rmSync(work, { recursive: true, force: true });
});

test("importar -> ver -> guardar -> reabrir", async ({ page }) => {
  const folder = join(work, "proyecto");
  await page.goto(url);
  await expect(page.getByRole("heading", { name: "AIDivid" })).toBeVisible();
  expect(page.url()).not.toContain("token"); // el token se borra de la URL

  await page.getByLabel("Carpeta del proyecto").fill(folder);
  await page.getByRole("button", { name: "Crear" }).click();
  await expect(page.getByRole("heading", { name: /Proyecto — Mi proyecto/ })).toBeVisible();

  await page.getByLabel("Ruta absoluta del archivo").fill(video);
  await page.getByRole("button", { name: "Importar" }).click();
  await expect(page.getByRole("img", { name: /Miniatura/ })).toBeVisible();
  await expect.poll(() =>
    page.locator("img").evaluate((el: HTMLImageElement) => el.naturalWidth),
  ).toBeGreaterThan(0);

  const player = page.locator("video");
  await expect(player).toBeVisible();
  await expect.poll(() => player.evaluate((el: HTMLVideoElement) => el.readyState)).toBeGreaterThanOrEqual(1);
  expect(await player.evaluate((el: HTMLVideoElement) => el.duration)).toBeGreaterThan(1.5);

  await page.getByRole("button", { name: "Guardar" }).click();

  // Edición: pista, clip, dividir, deshacer/rehacer y exportar.
  await page.getByRole("button", { name: "+ Pista de vídeo" }).click();
  await expect(page.getByRole("group", { name: /^Pista video/ })).toBeVisible();
  await page.getByRole("button", { name: "Añadir medio seleccionado" }).click();
  const clips = page.getByRole("button", { name: /^Clip clip-/ });
  await expect(clips).toHaveCount(1);
  await clips.first().click();
  await page.getByLabel("Fotograma de corte").fill("20");
  await page.getByRole("button", { name: "Dividir" }).click();
  await expect(clips).toHaveCount(2);
  await page.getByRole("button", { name: "Deshacer" }).click();
  await expect(clips).toHaveCount(1);
  await page.getByRole("button", { name: "Rehacer" }).click();
  await expect(clips).toHaveCount(2);

  await expectAccessible(page);

  // Herramientas: control de calidad e idioma.
  await page.getByRole("button", { name: "Comprobar calidad" }).click();
  await expect(page.getByRole("status").filter({ hasText: /calidad/ })).toBeVisible();
  await page.getByLabel("Idioma").selectOption("en");
  await expect(page.getByRole("heading", { name: "Timeline" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Undo" })).toBeVisible();
  await expectAccessible(page);
  await page.getByLabel("Language").selectOption("es");
  await expect(page.getByRole("heading", { name: "Línea de tiempo" })).toBeVisible();

  const exported = join(work, "salida.mp4");
  await page.getByLabel("Archivo de salida (ruta absoluta)").fill(exported);
  await page.getByRole("button", { name: "Exportar" }).click();
  await expect(page.getByRole("status").filter({ hasText: "done" })).toBeVisible({ timeout: 30_000 });
  const ffprobe = process.env.AIDIVID_FFPROBE || "ffprobe";
  const probe = spawnSync(
    ffprobe,
    ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", exported],
    { encoding: "utf8" },
  );
  expect(Number(probe.stdout.trim())).toBeGreaterThan(1.5);

  await page.getByRole("button", { name: "Guardar" }).click();

  // Reabrir en una página nueva: el estado vuelve del disco.
  await page.goto(url);
  await page.getByLabel("Carpeta del proyecto").fill(folder);
  await page.getByRole("button", { name: "Abrir" }).click();
  await expect(page.getByRole("img", { name: /Miniatura/ })).toBeVisible();
});
