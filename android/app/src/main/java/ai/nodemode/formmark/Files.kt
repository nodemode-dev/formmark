package ai.nodemode.formmark

import android.content.Context
import android.net.Uri
import android.provider.DocumentsContract
import android.provider.OpenableColumns
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream

object Files {
    private const val NAME_MAX = 120
    private const val SIZE_CAP = 256L shl 20
    const val SVG_CAP = 2_000_000L
    private val unsafe = Regex("[^A-Za-z0-9 ._()-]")
    val OPENED = setOf("otf", "ttf", "woff", "woff2", "svg")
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
    )

    fun home(context: Context): File = File(context.filesDir, "FormMark").canonicalFile.apply { mkdirs() }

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

    fun bringIn(context: Context, uri: Uri, mime: String?): File? = runCatching {
        if (uri.scheme != "content") return null
        val given = displayName(context, uri)?.let { unsafe.replace(it, "_").trim('.', ' ') }.orEmpty()
        val typed = given.substringAfterLast('.', "").lowercase()
        val ending = if (typed in OPENED) typed else ENDINGS[mime?.lowercase()] ?: return null
        val cap = if (ending == "svg") SVG_CAP else SIZE_CAP
        val stem = given.ifEmpty { "Shared.$ending" }.take(NAME_MAX)
        val name = if (stem.lowercase().endsWith(".$ending")) stem else "$stem.$ending"
        val inbox = File(home(context), "Inbox").apply { mkdirs() }
        var target = File(inbox, name)
        var n = 2
        while (target.exists()) target = File(inbox, "${name.removeSuffix(".$ending")} ($n).$ending").also { n++ }
        val copied = context.contentResolver.openInputStream(uri)?.use { input ->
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
        }
        if (copied != true) {
            target.delete()
            return null
        }
        target
    }.getOrNull()

    fun copyOut(context: Context, file: File, uri: Uri): Boolean = runCatching {
        context.contentResolver.openOutputStream(uri, "wt")?.use { out -> FileInputStream(file).use { it.copyTo(out) } } != null
    }.getOrDefault(false)

    fun copyFolderOut(context: Context, folder: File, tree: Uri): Int {
        val parent = DocumentsContract.buildDocumentUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree))
        var copied = 0
        folder.listFiles()?.filter { it.isFile }?.sortedBy { it.name }?.forEach { file ->
            val made = runCatching { DocumentsContract.createDocument(context.contentResolver, parent, "application/octet-stream", file.name) }.getOrNull()
            if (made != null && copyOut(context, file, made)) copied++
        }
        return copied
    }
}
