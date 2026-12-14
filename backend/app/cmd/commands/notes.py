from app.cmd.registry import CommandError, Param, command

TEXT_MAX = 2000


@command(
    "note.add",
    "Add Note",
    "Add a note with the given text to the end of the list.",
    params=(Param("text", "string", "The note's text, one line or several.", True, TEXT_MAX),),
    destructive=False,
    idempotent=False,
)
def add(doc, text: str) -> dict:
    words = text.strip()
    if not words:
        raise CommandError("A note needs some text.")
    note = {"id": doc.new_id(), "text": words}
    doc.notes.append(note)
    return {"note": note}


@command(
    "note.remove",
    "Remove Note",
    "Remove the note with the given id from the list.",
    params=(Param("id", "string", "The id of the note, as the document lists it.", True, 40),),
    destructive=False,
    idempotent=False,
)
def remove(doc, id: str) -> dict:
    kept = [n for n in doc.notes if n["id"] != id]
    if len(kept) == len(doc.notes):
        raise CommandError("There is no note %s." % id)
    doc.notes = kept
    return {"removed": id}


@command("note.clear", "Clear Notes", "Remove every note from the list.", destructive=False, idempotent=True)
def clear(doc) -> dict:
    count = len(doc.notes)
    doc.notes = []
    return {"removed": count}
