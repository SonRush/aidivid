import { type ChildProcess, spawn, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import AxeBuilder from "@axe-core/playwright";
import { type Page, expect, test } from "@playwright/test";

const repo = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..", "..");
let server: ChildProcess;
let url = "";
let work = "";
let video = "";
let tone = "";

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}

test.beforeAll(async () => {
  // Carpeta de trabajo dentro del proyecto (ignorada por git), no en el Temp de C:.
  const base = join(repo, "apps", "ui", ".e2e-work");
  mkdirSync(base, { recursive: true });
  work = mkdtempSync(join(base, "run-"));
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
  tone = join(work, "tono.wav");
  const wav = spawnSync(ffmpeg, ["-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=2", "-t", "2", tone], { encoding: "utf8" });
  if (wav.status !== 0) throw new Error(`ffmpeg falló: ${wav.stderr}`);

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

test("editor: importar -> editar en la línea de tiempo -> exportar -> reabrir", async ({ page }) => {
  const folder = join(work, "proyecto");
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url);
  await expect(page.getByRole("heading", { name: "AIDivid" })).toBeVisible();
  expect(page.url()).not.toContain("token"); // el token se borra de la URL

  // Pantalla de inicio -> solo editor.
  await page.getByLabel("Carpeta del proyecto").fill(folder);
  await page.getByRole("button", { name: "Crear proyecto nuevo" }).click();
  await expect(page.getByText("Proyecto: Mi proyecto")).toBeVisible();
  await expect(page.getByLabel("Carpeta del proyecto")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Biblioteca de medios" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Asistente de IA" })).toBeVisible();

  // Biblioteca: importar -> miniatura y vista previa en el monitor.
  await page.getByLabel("Elegir archivos de mi equipo").setInputFiles(video);
  const thumb = page.getByRole("img", { name: /Miniatura/ });
  await expect(thumb).toBeVisible();
  await expect.poll(() => thumb.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(0);
  const player = page.locator("video");
  await expect(player).toBeVisible();
  await expect.poll(() => player.evaluate((el: HTMLVideoElement) => el.readyState)).toBeGreaterThanOrEqual(1);
  expect(await player.evaluate((el: HTMLVideoElement) => el.duration)).toBeGreaterThan(1.5);

  // Arrastrar el medio a la línea de tiempo (sin pistas: crea la pista sola).
  await page.getByRole("button", { name: "Añadir a la línea de tiempo: video", exact: false }).click();
  await expect(page.getByRole("group", { name: /^Pista video/ })).toBeVisible();
  const clips = page.getByRole("button", { name: /^Clip clip-/ });
  await expect(clips).toHaveCount(1);
  await page.getByRole("button", { name: "+ Pista de vídeo" }).click();
  const lanes = page.getByRole("group", { name: /^Pista video/ });
  await expect(lanes).toHaveCount(2);
  await page.getByRole("img", { name: /Miniatura/ }).dragTo(lanes.nth(1).locator(".lane-body"), { targetPosition: { x: 300, y: 20 } });
  await expect(clips).toHaveCount(2);

  // Cabezal sincronizado: Espacio reproduce y el código de tiempo avanza.
  const timecode = page.getByLabel("Cabezal de reproducción").last();
  await page.locator(".ruler").click({ position: { x: 20, y: 10 } });
  await clips.first().focus();
  await page.keyboard.press("Space");
  await expect(timecode).not.toContainText("00:00:00 /", { timeout: 5000 });
  await page.keyboard.press("Space");
  await expect(page.getByRole("button", { name: "Reproducir" })).toBeVisible();

  // Cortar con la tecla C en el cabezal (a ~1 s del inicio del primer clip).
  await page.locator(".ruler").click({ position: { x: 100, y: 10 } });
  await clips.first().click();
  await page.keyboard.press("c");
  await expect(clips).toHaveCount(3);
  await page.getByRole("button", { name: "Deshacer" }).click();
  await expect(clips).toHaveCount(2);
  await page.getByRole("button", { name: "Rehacer" }).click();
  await expect(clips).toHaveCount(3);

  // Mover un clip arrastrándolo y recortar por el borde.
  const last = clips.last();
  const before = await last.boundingBox();
  if (!before) throw new Error("sin clip");
  await page.mouse.move(before.x + before.width / 2, before.y + before.height / 2);
  await page.mouse.down();
  await page.mouse.move(before.x + before.width / 2 + 80, before.y + before.height / 2, { steps: 6 });
  await page.mouse.up();
  await expect.poll(async () => (await clips.last().boundingBox())?.x ?? 0).toBeGreaterThan(before.x + 40);
  const moved = await clips.last().boundingBox();
  if (!moved) throw new Error("sin clip");
  await page.mouse.move(moved.x + moved.width - 3, moved.y + moved.height / 2);
  await page.mouse.down();
  await page.mouse.move(moved.x + moved.width - 33, moved.y + moved.height / 2, { steps: 6 });
  await page.mouse.up();
  await expect.poll(async () => (await clips.last().boundingBox())?.width ?? 0).toBeLessThan(moved.width - 15);

  // Audio: pista de audio con forma de onda.
  await page.getByLabel("Elegir archivos de mi equipo").setInputFiles(tone);
  await page.getByRole("button", { name: /^Añadir a la línea de tiempo: audio/ }).click();
  await expect(page.getByRole("group", { name: /^Pista audio/ })).toBeVisible();
  await expect(clips).toHaveCount(4);
  const wave = page.locator(".clip.audio img.wave");
  await expect(wave).toHaveCount(1);
  await expect.poll(() => wave.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(0);

  // Propiedades del clip seleccionado.
  await page.locator(".clip.video").last().click();
  const volume = page.getByLabel("Volumen del clip (dB)");
  await volume.fill("-6");
  await volume.press("Enter");
  await expect(volume).toHaveValue("-6");
  if (process.env.E2E_SHOT) await page.screenshot({ path: process.env.E2E_SHOT });

  await expectAccessible(page);

  // Herramientas (menú) e idioma.
  await page.getByRole("button", { name: "Herramientas" }).click();
  const tools = page.getByRole("dialog", { name: "Herramientas" });
  await tools.getByRole("button", { name: "Comprobar calidad" }).click();
  await expect(tools.getByRole("status").filter({ hasText: /calidad/ })).toBeVisible();
  await tools.getByRole("tab", { name: "IA local" }).click();
  await expect(tools.getByRole("button", { name: "Separar voz y resto del medio seleccionado" })).toBeDisabled();
  await expectAccessible(page);
  await tools.getByRole("button", { name: "Cerrar" }).click();
  await page.getByLabel("Idioma").selectOption("en");
  await expect(page.getByRole("heading", { name: "Timeline" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Undo" })).toBeVisible();
  await expectAccessible(page);
  await page.getByLabel("Language").selectOption("es");
  await expect(page.getByRole("heading", { name: "Línea de tiempo" })).toBeVisible();

  // Exportar desde el diálogo; la salida va a <proyecto>/exports/.
  await page.getByRole("button", { name: "Exportar" }).click();
  const dialog = page.getByRole("dialog", { name: "Exportar video" });
  await dialog.getByLabel("Nombre del archivo (sin extensión)").fill("salida");
  await dialog.getByRole("button", { name: "Exportar" }).click();
  await expect(dialog.getByRole("status").filter({ hasText: "done" })).toBeVisible({ timeout: 30_000 });
  const exported = join(folder, "exports", "salida.mp4");
  const ffprobe = process.env.AIDIVID_FFPROBE || "ffprobe";
  const probe = spawnSync(
    ffprobe,
    ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", exported],
    { encoding: "utf8" },
  );
  expect(Number(probe.stdout.trim())).toBeGreaterThan(1.5);
  await dialog.getByRole("button", { name: "Cerrar" }).click();

  await page.getByRole("button", { name: "Guardar" }).click();

  // Reabrir en una página nueva: el estado vuelve del disco.
  const again = await page.context().newPage();
  await again.goto(url);
  await again.getByLabel("Carpeta del proyecto").fill(folder);
  await again.getByRole("button", { name: "Abrir proyecto existente" }).click();
  await expect(again.getByRole("img", { name: /Miniatura/ })).toBeVisible();
  await expect(again.getByRole("button", { name: /^Clip clip-/ })).toHaveCount(4);
});
