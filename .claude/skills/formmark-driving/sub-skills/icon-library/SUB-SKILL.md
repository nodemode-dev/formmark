---
name: icon-library
description: Finding icons in FormMark's library, placing them in the open set, copying them as SVG or JSX, their licences and credit, and organizing the library when asked. Use when searching for or reusing library icons.
---

# Icon library

Finding and using icons from FormMark's library: ten bundled open sets (38,971 icons), the person's imports and added projects. The library is separate from the open project; searching and reading change nothing.

## Find

1. `library.search` with `query` in the search language: words match name prefixes, tags, descriptions and categories; `"exact phrase"`; `-exclude`; filters `set:lucide`, `tag:arrow`, `style:fill`, `category:...`, `licence:MIT`, `starred:yes`, `name:/regex/`. Results carry `set`, `name`, `licence`, `credit` and the `svg`.
2. Prefer one consistent set for a project: once an icon is chosen from Lucide, search with `set:lucide` for the rest so stroke widths and style match.
3. To look at an icon without a tool call, read the resource `formmark://library/SET/NAME.svg`.
4. `library.similar` finds icons shaped like one you have; `library.sets` lists sets, smart sets and the styles and categories to filter by.

## Use

- `library.add_to_set` with `icon` as `set:name` (like `lucide:arrow-left`) places an editable copy in the open icon set, fitted to the artboard; give `name` to rename it. It is one undo step.
- `library.get_svg` with `format` svg, jsx, data_uri or name gives text to hand back to the person.
- `library.export` writes a set or a search's icons to a folder as SVG files.

## Licences and credit

Every result names its licence. When an icon has a `credit` (Solar icons: "Solar icons by 480 Design (CC BY 4.0)"), tell the person the credit must be shown wherever the icon is used. Do not mix icons from sets whose licences the person has not accepted for their project; ask first if unsure.

## Organize, only when asked

`library.tag`, `library.star`, `library.smart_set`, `library.set_info`, the imports (`library.import_folder`, `library.import_font`, `library.import_sprite`, `library.add_project`), `library.remove_set` and `library.backup` change the person's library. Use them only when the person asks for that change.

## Traps

- `set:` takes a set's id or name; ids are lower case like `ph` (Phosphor) and `bi` (Bootstrap Icons).
- Searches return at most 500 at a time; use `offset` for more, and narrow the query rather than paging through thousands.
- `library.add_to_set` needs an open icon set; in a font it is refused.
