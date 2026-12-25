package ai.nodemode.formmark

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.DocumentsContract
import android.provider.OpenableColumns
import android.webkit.MimeTypeMap
import org.json.JSONObject
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream

object Files {
    private const val NAME_MAX = 120
    private const val SIZE_CAP = 256L shl 20
    private const val TREE_FILES = 60_000
    private const val PROJECT_ENDING = ".fmark"
    const val SVG_CAP = 2_000_000L
    private val unsafe = Regex("[^\\p{L}\\p{N} ._()-]")
    val OPENED = setOf("otf", "ttf", "woff", "woff2", "svg", "fmark")
    val PICKED = OPENED + setOf("vfj", "json", "py", "png", "jpg", "jpeg")
    private val ENDINGS = mapOf(
        "font/otf" to "otf",
        "font/ttf" to "ttf",
        "font/woff" to "woff",
        "font/woff2" to "woff2",
        "font/sfnt" to "otf",
        "application/font-sfnt" to "otf",
        "application/x-font-otf" to "otf",
        "application/x-font-ttf" to "ttf",
        "application/vnd.ms-opentype" to "otf",
        "application/font-woff" to "woff",
        "image/svg+xml" to "svg",
        "image/png" to "png",
        "image/jpeg" to "jpg",
        "application/json" to "json",
    )

    fun home(context: Context): File = File(context.filesDir, "FormMark").canonicalFile.apply { mkdirs() }

    fun outbox(context: Context): File = free(File(home(context), "Outbox").apply { mkdirs() }, System.currentTimeMillis().toString()).apply { mkdirs() }

    fun tidy(context: Context) {
        for (name in listOf("Outbox", "Inbox")) runCatching { File(home(context), name).deleteRecursively() }
    }

    fun inside(context: Context, path: String): File? {
        val file = runCatching { File(path).canonicalFile }.getOrNull() ?: return null
        val root = context.filesDir.canonicalFile
        return file.takeIf { (it.isFile || it.isDirectory) && it.path.startsWith(root.path + File.separator) }
    }

    fun displayName(context: Context, uri: Uri): String? = runCatching {
        context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { cursor ->
            if (cursor.moveToFirst()) cursor.getString(0) else null
        }
    }.getOrNull() ?: uri.lastPathSegment?.substringAfterLast('/')

    fun bringIn(context: Context, uri: Uri, mime: String?, allowed: Set<String> = OPENED): File? = runCatching {
        if (uri.scheme != "content") return null
        val given = displayName(context, uri)?.let { unsafe.replace(it, "_").trim('.', ' ') }.orEmpty()
        val typed = given.substringAfterLast('.', "").lowercase()
        val ending = if (typed in allowed) typed else (ENDINGS[mime?.lowercase()] ?: sniff(context, uri))?.takeIf { it in allowed } ?: return null
        val cap = if (ending == "svg") SVG_CAP else SIZE_CAP
        val stem = given.ifEmpty { "Shared.$ending" }
        val name = if (stem.lowercase().endsWith(".$ending")) "${stem.dropLast(ending.length + 1).take(NAME_MAX)}.$ending" else "${stem.take(NAME_MAX)}.$ending"
        val target = free(inbox(context), name)
        if (!bringBytes(context, uri, target, cap)) {
            target.delete()
            return null
        }
        target
    }.getOrNull()

    fun copyOut(context: Context, file: File, uri: Uri): Boolean = runCatching {
        context.contentResolver.openOutputStream(uri, "wt")?.use { out -> FileInputStream(file).use { it.copyTo(out) } } != null
    }.getOrDefault(false)

    class Copied(val done: Int, val of: Int, val name: String)

    fun copyTree(context: Context, from: File, tree: Uri): Copied {
        val of = from.walkTopDown().count { it.isFile }
        val resolver = context.contentResolver
        val root = DocumentsContract.buildDocumentUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree))
        val name = freeName(from.name, children(context, tree, DocumentsContract.getTreeDocumentId(tree)).map { it.name.lowercase() }.toSet())
        val top = runCatching { DocumentsContract.createDocument(resolver, root, DocumentsContract.Document.MIME_TYPE_DIR, name) }.getOrNull()
            ?: return Copied(0, of, name)
        var done = 0
        fun into(folder: File, parent: Uri) {
            for (child in folder.listFiles().orEmpty().sortedBy { it.name }) {
                val mime = if (child.isDirectory) DocumentsContract.Document.MIME_TYPE_DIR else mimeOf(child.name)
                val made = runCatching { DocumentsContract.createDocument(resolver, parent, mime, child.name) }.getOrNull() ?: continue
                if (child.isDirectory) into(child, made) else if (copyOut(context, child, made)) done++
            }
        }
        into(from, top)
        return Copied(done, of, displayName(context, top) ?: name)
    }

    fun bringTree(context: Context, tree: Uri): File? {
        val id = DocumentsContract.getTreeDocumentId(tree)
        val given = displayName(context, DocumentsContract.buildDocumentUriUsingTree(tree, id)).orEmpty()
        val target = free(inbox(context), unsafe.replace(given, "_").trim('.', ' ').ifEmpty { "Folder" }.take(NAME_MAX))
        var files = 0
        var bytes = 0L
        fun into(folder: File, parent: String): Boolean {
            if (!folder.mkdirs() && !folder.isDirectory) return false
            for (child in children(context, tree, parent)) {
                if (child.name.isEmpty() || child.name.contains('/') || child.name == "." || child.name == "..") continue
                if (child.folder) {
                    if (!into(File(folder, child.name), child.id)) return false
                    continue
                }
                if (++files > TREE_FILES) return false
                val out = File(folder, child.name)
                if (!bringBytes(context, DocumentsContract.buildDocumentUriUsingTree(tree, child.id), out, SIZE_CAP - bytes)) return false
                bytes += out.length()
            }
            return true
        }
        if (runCatching { into(target, id) }.getOrDefault(false) && files > 0) return target
        target.deleteRecursively()
        return null
    }

    fun projectFor(context: Context, uri: String, name: String): String {
        val known = links(context).all.entries.firstOrNull { (path, kept) ->
            runCatching { JSONObject(kept.toString()).getString("id") == uri }.getOrDefault(false) && File(path).isDirectory
        }
        if (known != null) return known.key
        val stem = unsafe.replace(name.removeSuffix(PROJECT_ENDING), "_").trim('.', ' ').ifEmpty { "Project" }.take(NAME_MAX)
        return free(File(home(context), "Projects").apply { mkdirs() }, stem + PROJECT_ENDING).path
    }

    fun link(context: Context, project: String, uri: Uri): Boolean {
        val both = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
        runCatching { context.contentResolver.takePersistableUriPermission(uri, both) }
        if (context.contentResolver.persistedUriPermissions.none { it.uri == uri && it.isWritePermission }) return false
        val before = linked(context, project)?.optString("id")
        val kept = JSONObject().put("id", uri.toString()).put("name", displayName(context, uri).orEmpty()).put("stamp", stamp(context, uri))
        links(context).edit().putString(project, kept.toString()).apply()
        if (before != null && before != uri.toString()) runCatching { context.contentResolver.releasePersistableUriPermission(Uri.parse(before), both) }
        return true
    }

    fun linked(context: Context, project: String): JSONObject? = links(context).getString(project, null)?.let { runCatching { JSONObject(it) }.getOrNull() }

    fun stamp(context: Context, uri: Uri): String = runCatching {
        context.contentResolver.query(uri, arrayOf(DocumentsContract.Document.COLUMN_LAST_MODIFIED, DocumentsContract.Document.COLUMN_SIZE), null, null, null)?.use { cursor ->
            if (cursor.moveToFirst()) "${cursor.getLong(0)}:${cursor.getLong(1)}" else ""
        }
    }.getOrNull().orEmpty()

    private fun sniff(context: Context, uri: Uri): String? {
        val head = ByteArray(4)
        val read = context.contentResolver.openInputStream(uri)?.use { it.read(head) } ?: 0
        return if (read < 4) null else when (String(head, Charsets.ISO_8859_1)) {
            "PK\u0003\u0004" -> "fmark"
            "OTTO" -> "otf"
            "\u0000\u0001\u0000\u0000", "true" -> "ttf"
            "wOFF" -> "woff"
            "wOF2" -> "woff2"
            else -> null
        }
    }

    private fun links(context: Context) = context.getSharedPreferences("documents", Context.MODE_PRIVATE)

    private fun inbox(context: Context): File = File(home(context), "Inbox").apply { mkdirs() }

    private fun mimeOf(name: String): String =
        MimeTypeMap.getSingleton().getMimeTypeFromExtension(name.substringAfterLast('.', "").lowercase()) ?: "application/octet-stream"

    private class Child(val id: String, val name: String, val folder: Boolean)

    private fun children(context: Context, tree: Uri, parent: String): List<Child> = runCatching {
        val columns = arrayOf(DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME, DocumentsContract.Document.COLUMN_MIME_TYPE)
        context.contentResolver.query(DocumentsContract.buildChildDocumentsUriUsingTree(tree, parent), columns, null, null, null)?.use { cursor ->
            generateSequence { if (cursor.moveToNext()) Child(cursor.getString(0), cursor.getString(1).orEmpty(), cursor.getString(2) == DocumentsContract.Document.MIME_TYPE_DIR) else null }.toList()
        }
    }.getOrNull().orEmpty()

    private fun freeName(name: String, taken: Set<String>): String {
        val stem = name.substringBeforeLast('.', name)
        val ending = name.removePrefix(stem)
        var free = name
        var n = 2
        while (free.lowercase() in taken) free = "$stem (${n++})$ending"
        return free
    }

    private fun free(folder: File, name: String): File = File(folder, freeName(name, folder.list().orEmpty().map { it.lowercase() }.toSet()))

    private fun bringBytes(context: Context, uri: Uri, target: File, cap: Long): Boolean = context.contentResolver.openInputStream(uri)?.use { input ->
        FileOutputStream(target).use { out ->
            val buffer = ByteArray(1 shl 16)
            var total = 0L
            while (true) {
                val read = input.read(buffer)
                if (read < 0) break
                total += read
                if (total > cap) return@use false
                out.write(buffer, 0, read)
            }
            true
        }
    } ?: false
}
