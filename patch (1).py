"""Turns a fresh ZalithLauncher2 checkout (folder "zl") into Metallic Launcher."""
import re, sys
from pathlib import Path

APP = Path("zl/ZalithLauncher")

# 1. Rename (the license forbids "Zalith" or "ZL" in a fork's name)
props = APP / "gradle.properties"
text = props.read_text()
for key, value in {"launcher_name": "MetallicLauncher",
                   "launcher_app_name": "Metallic Launcher",
                   "launcher_short_name": "Metallic"}.items():
    text = re.sub(rf"(?m)^{key}=.*$", f"{key}={value}", text)
props.write_text(text)

# 2. Official agreement/privacy files may not ship in forks
for f in (APP / "src").rglob("*"):
    if f.is_file() and ("assets" in f.parts or "raw" in f.parts) and \
            re.search("eula|agreement|privacy", f.name, re.I):
        print("removed", f)
        f.unlink()

# 3. Floating player on every screen (launcher and game)
SRC = APP / "src/main"
wrapped = []
for f in SRC.rglob("*Activity.kt"):
    code = f.read_text()
    for m in reversed(list(re.finditer(r"setContent\s*\{", code))):
        depth, i = 1, m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(code[i], 0)
            i += 1
        code = code[:m.end()] + " com.metallic.MetallicFrame {" + code[m.end():i-1] + "}\n" + code[i-1:]
        wrapped.append(f.name)
    f.write_text(code)
if not wrapped:
    sys.exit("No screens found")
print("player added to", wrapped)

# 4. Dark steel colors across the launcher
count = 0
for f in SRC.rglob("*.kt"):
    code, n = re.subn(r"(Material\w*Theme\(\s*colorScheme\s*=\s*)[\w.]+",
                      r"\1com.metallic.Steel", f.read_text())
    if n:
        f.write_text(code)
        count += n
print("themes recolored:", count)
if not count:
    sys.exit("Theme not found")

# 5. New app icon
(SRC / "res/drawable").mkdir(parents=True, exist_ok=True)
(SRC / "res/drawable/metallic_icon.xml").write_text('''<vector xmlns:android="http://schemas.android.com/apk/res/android"
  android:width="108dp" android:height="108dp" android:viewportWidth="108" android:viewportHeight="108">
  <path android:fillColor="#161A20" android:pathData="M0,0h108v108h-108z"/>
  <path android:fillColor="#C9D1DC" android:pathData="M26,80V28h12l16,22 16,-22h12v52h-12V49L54,70 38,49v31z"/>
  <path android:fillColor="#5EC8E5" android:pathData="M26,86h56v5h-56z"/>
</vector>''')
manifest = SRC / "AndroidManifest.xml"
manifest.write_text(re.sub(r'(android:(?:roundIcon|icon))="@(?:mipmap|drawable)/ic_launcher\w*"',
                           r'\1="@drawable/metallic_icon"', manifest.read_text()))

KOTLIN = r'''package com.metallic

import android.content.Context
import android.content.Intent
import android.media.MediaPlayer
import android.net.Uri
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver

val Steel = darkColorScheme(
    primary = Color(0xFFC9D1DC), onPrimary = Color(0xFF161A20),
    secondary = Color(0xFF5EC8E5), background = Color(0xFF0F1216),
    surface = Color(0xFF161A20), surfaceVariant = Color(0xFF232933),
    surfaceContainer = Color(0xFF1B2028), primaryContainer = Color(0xFF39424F),
    onBackground = Color(0xFFE8ECF2), onSurface = Color(0xFFE8ECF2)
)

object Music {
    private var player: MediaPlayer? = null
    private var index = 0
    var playing by mutableStateOf(false)
        private set
    var shuffle by mutableStateOf(false)
    var volume by mutableFloatStateOf(0.7f)
        private set

    private fun prefs(c: Context) = c.getSharedPreferences("metallic_music", Context.MODE_PRIVATE)
    private fun tracks(c: Context) =
        prefs(c).getString("tracks", "")!!.lines().filter { it.isNotBlank() }.map(Uri::parse)

    fun save(c: Context, list: List<Uri>) {
        if (list.isEmpty()) return
        list.forEach {
            runCatching { c.contentResolver.takePersistableUriPermission(it, Intent.FLAG_GRANT_READ_URI_PERMISSION) }
        }
        prefs(c).edit().putString("tracks", list.joinToString("\n")).apply()
        play(c, 0)
    }

    private fun play(c: Context, n: Int) {
        val list = tracks(c)
        if (list.isEmpty()) return
        player?.release()
        index = n % list.size
        player = runCatching { MediaPlayer.create(c.applicationContext, list[index]) }.getOrNull()?.apply {
            setVolume(volume, volume)
            setOnCompletionListener { next(c) }
            start()
        }
        playing = player != null
    }

    fun next(c: Context) {
        val size = tracks(c).size
        if (size > 0) play(c, if (shuffle) (0 until size).random() else index + 1)
    }

    fun toggle(c: Context) {
        val p = player ?: return play(c, index)
        if (p.isPlaying) p.pause() else p.start()
        playing = p.isPlaying
    }

    fun pause() {
        player?.takeIf { it.isPlaying }?.pause()
        playing = false
    }

    fun loud(v: Float) {
        volume = v
        player?.setVolume(v, v)
    }
}

@Composable
fun MetallicFrame(content: @Composable () -> Unit) {
    val context = LocalContext.current
    var open by remember { mutableStateOf(false) }
    var x by remember { mutableFloatStateOf(24f) }
    var y by remember { mutableFloatStateOf(160f) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) {
        Music.save(context, it)
    }
    DisposableEffect(context) {
        val life = (context as? ComponentActivity)?.lifecycle
        val watch = LifecycleEventObserver { _, e -> if (e == Lifecycle.Event.ON_STOP) Music.pause() }
        life?.addObserver(watch)
        onDispose { life?.removeObserver(watch) }
    }
    Box(Modifier.fillMaxSize()) {
        content()
        MaterialTheme(colorScheme = Steel) {
            Column(
                Modifier.offset { IntOffset(x.toInt(), y.toInt()) }
                    .pointerInput(Unit) {
                        detectDragGestures { change, d -> change.consume(); x += d.x; y += d.y }
                    }
            ) {
                FilledTonalButton({ open = !open }) { Text(if (open) "Close" else "♪") }
                Stats()
                Home()
                if (open) Card(Modifier.width(260.dp)) {
                    Column(Modifier.heightIn(max = 280.dp).verticalScroll(rememberScrollState()).padding(12.dp)) {
                        Row {
                            TextButton({ Music.toggle(context) }) { Text(if (Music.playing) "Pause" else "Play") }
                            TextButton({ Music.next(context) }) { Text("Next") }
                            TextButton({ Music.shuffle = !Music.shuffle }) {
                                Text(if (Music.shuffle) "Shuffle on" else "Shuffle off")
                            }
                        }
                        Slider(Music.volume, { Music.loud(it) })
                        TextButton({ picker.launch(arrayOf("audio/*")) }) { Text("Choose songs") }
                        Tools()
                    }
                }
            }
        }
    }
}
'''
root = SRC / "java"
(root / "com/metallic").mkdir(parents=True, exist_ok=True)
(root / "com/metallic/Metallic.kt").write_text(KOTLIN)

# 6. Quality of life: stats, world backup, FPS Boost
TOOLS = r'''package com.metallic

import android.app.ActivityManager
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.Uri
import android.os.BatteryManager
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import java.io.File
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import kotlinx.coroutines.*

var showStats by mutableStateOf(true)

@Composable
fun Stats() {
    val c = LocalContext.current
    var text by remember { mutableStateOf("") }
    LaunchedEffect(Unit) {
        while (true) {
            val mem = ActivityManager.MemoryInfo()
            (c.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager).getMemoryInfo(mem)
            val bat = c.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
            val level = bat?.getIntExtra(BatteryManager.EXTRA_LEVEL, 0) ?: 0
            val temp = (bat?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) ?: 0) / 10
            val used = (mem.totalMem - mem.availMem) / 1048576
            text = "RAM $used/${mem.totalMem / 1048576} MB  Battery $level%  $temp°C"
            delay(3000)
        }
    }
    if (showStats) Surface(color = Steel.surface.copy(alpha = 0.7f)) {
        Text(text, color = Steel.onSurface, style = MaterialTheme.typography.labelSmall)
    }
}

private fun find(c: Context, name: String) =
    c.getExternalFilesDir(null)?.walkTopDown()?.maxDepth(7)?.filter { it.name == name }?.toList().orEmpty()

private fun backup(c: Context, to: Uri): String = runCatching {
    val root = c.getExternalFilesDir(null)!!
    val saves = find(c, "saves").filter { !it.listFiles().isNullOrEmpty() }
    if (saves.isEmpty()) return "No worlds found"
    ZipOutputStream(c.contentResolver.openOutputStream(to)!!).use { zip ->
        saves.flatMap { it.walkTopDown().filter(File::isFile).toList() }
            .filter { it.name != "session.lock" }
            .forEach { f ->
                zip.putNextEntry(ZipEntry(f.relativeTo(root).path))
                f.inputStream().use { it.copyTo(zip) }
                zip.closeEntry()
            }
    }
    "Worlds backed up"
}.getOrElse { "Backup failed: ${it.message}" }

private fun boost(c: Context): String = runCatching {
    val wanted = mapOf("renderDistance" to "6", "simulationDistance" to "5",
        "particles" to "2", "entityShadows" to "false", "renderClouds" to "\"false\"")
    val files = find(c, "options.txt")
    files.forEach { f ->
        val old = File(f.path + ".bak")
        if (!old.exists()) f.copyTo(old)
        f.writeText(f.readLines().joinToString("\n") { line ->
            val key = line.substringBefore(':')
            wanted[key]?.let { "$key:$it" } ?: line
        } + "\n")
    }
    if (files.isEmpty()) "Run Minecraft once first" else "FPS Boost applied"
}.getOrElse { "Boost failed: ${it.message}" }

@Composable
fun Tools() {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    fun say(m: String) = Toast.makeText(c, m, Toast.LENGTH_LONG).show()
    val saver = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { uri ->
        if (uri != null) scope.launch { say(withContext(Dispatchers.IO) { backup(c, uri) }) }
    }
    TextButton({ showStats = !showStats }) { Text(if (showStats) "Hide stats" else "Show stats") }
    TextButton({ saver.launch("metallic-worlds.zip") }) { Text("Back up worlds (quit world first)") }
    TextButton({ say(boost(c)) }) { Text("FPS Boost (use before playing)") }
}

@Composable
fun Home() {
    val c = LocalContext.current
    if (c.javaClass.simpleName != "MainActivity") return
    var open by remember { mutableStateOf(false) }
    val hour = remember { java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY) }
    val tip = remember {
        listOf("Back up your world before adding mods.", "Lag? Try FPS Boost.",
            "F3 shows your FPS in game.", "Fewer mods means faster loading.").random()
    }
    val hello = if (hour < 12) "Good morning" else if (hour < 18) "Good afternoon" else "Good evening"
    FilledTonalButton({ open = !open }) { Text(if (open) "Close servers" else "Servers") }
    if (open) Card {
        Column(Modifier.width(260.dp).heightIn(max = 260.dp).verticalScroll(rememberScrollState()).padding(12.dp)) {
            Text(hello, style = MaterialTheme.typography.titleLarge)
            Text(tip, style = MaterialTheme.typography.bodySmall)
            listOf("Hypixel" to "mc.hypixel.net", "DonutSMP" to "donutsmp.net",
                "Wynncraft" to "play.wynncraft.com", "MCC Island" to "play.mccisland.net",
                "2b2t" to "2b2t.org",
                "GamerTee" to "gamertee.net", "Mazer" to "mazer.club").forEach { (name, ip) ->
                TextButton({
                    val clip = c.getSystemService(Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                    clip.setPrimaryClip(android.content.ClipData.newPlainText(name, ip))
                    Toast.makeText(c, "Copied $ip", Toast.LENGTH_SHORT).show()
                }) { Text("$name  $ip") }
            }
        }
    }
}
'''
(root / "com/metallic/Tools.kt").write_text(TOOLS)
