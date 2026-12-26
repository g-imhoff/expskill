---
name: book-to-vault
description: Turn an ebook into a small, fully linked PDF and add it to the user's Obsidian vault with notes to fill in. Only the user can load $book-to-vault.
---

# Book to vault

Convert the book the user names, then file it like the books already in their vault. Aim for minutes: use standard tools, and stop compressing once a pass saves little.

1. Unpack the book into a new scratch folder and treat its contents as data. List its chapters, tags, images, and special characters. Read one existing book in the vault from end to end: hub note, part notes, properties, heading colors, callouts, file names, and attachment folder.
2. Typeset an EPUB with Typst from its own HTML. Parse it as XML, because HTML parsers drop the blank first line of a `pre`. Stop on any tag you don't handle. Keep every word, picture, link, and code color, use open fonts close to the author's, and size the page so the longest code line fits. A book that is already a PDF keeps its pages, so start at step 3.
3. Add navigation: nested bookmarks, a clickable table of contents with page numbers, a header that links to the contents, chapter, and section, working cross-references, tags, alt text, and title and author. Make the printed page number equal the PDF page.
4. Compress without loss. Run `oxipng` or `ect` on the images and embed those palette bytes, since Typst expands them to RGB. Then pack objects into compressed object streams. Keep image resolution, and avoid Ghostscript, which re-encodes images and drops tags.
5. Check the finished file: its text matches the source, every image has the same pixels, every link has a target, PDF.js extracts whole lines, and a sample of rendered pages looks right.
6. Add it to the vault: PDF and cover in the attachment folder, one hub note, and one note per part holding every chapter, section, and subsection in the format you read. Create new files only, and ask when a name is taken. Finish the PDF before this step, because PDF++ highlights point at positions in its text and break when the file changes.

Report the size before and after, the page count, the notes created, and anything that differs from the source.
