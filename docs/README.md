# Strona alerty.klioba.com

To katalog publikowany na [alerty.klioba.com](https://alerty.klioba.com). Pliki HTML, CSS i JS są serwowane tak, jak leżą w repozytorium. Blog składa `scripts/build_blog.py` z plików Markdown.

## How to add a blog article

The blog is a set of Markdown files. You do not edit the HTML by hand.

1. **Where the file goes.** Create a new file in `blog/posts/`. The name should be short and use only lowercase letters, digits and hyphens, for example `blog/posts/jak-czytac-historie.md`. One file is one article.

2. **Front matter.** The first lines of the file must look like this (the three dashes open and close the block):

   ```
   ---
   title: Tytuł widoczny na stronie i w wynikach wyszukiwania
   description: Jedno–dwa zdania, które Google i portale społecznościowe pokażą pod tytułem.
   date: 2026-12-28
   slug: jak-czytac-historie
   ---
   ```

   - `title` — the article heading.
   - `description` — the unique meta description; keep it factual and short.
   - `date` — `YYYY-MM-DD`. Newer dates appear first on the list.
   - `slug` — optional. It becomes the address `/blog/<slug>/`. Use lowercase letters, digits and hyphens only. If you leave it out, the file name (without `.md`) is used.

3. **The slug.** After publishing, the article is at `https://alerty.klioba.com/blog/<slug>/`. Do not change a slug after the article is live, or old links will break. Two articles cannot share a slug.

4. **The text.** Write in Markdown under the front matter: paragraphs, `##` and `###` headings, lists, **bold**, *italic*, and links. Link to other pages of this site by file name, as on the map: `[Historia](historia.html)`, `[Mapa](./)`. External links use the full `https://` address.

5. **Images.** Put the image file in `blog/images/` (for example `blog/images/mapa.jpg`). In the article write `![Krótki opis obrazka](mapa.jpg)`. The generator copies the file to the site and fills in the path. Always give a short description in the square brackets.

6. **Build.** From the repository root run:

   ```
   python3 -I scripts/build_blog.py
   ```

   That writes `docs/blog/` (the list at `/blog/` and one folder per article) and rebuilds `docs/sitemap.xml`. The sitemap always includes the blog index and every article, with a `lastmod` date, so a new post is listed automatically. Then commit the Markdown file, any new image, and the generated files under `docs/blog/`, `docs/ld/` and `docs/sitemap.xml`.

7. **What happens next.** After the change is on `main`, the **Update data** workflow publishes the `docs/` folder to GitHub Pages, which serves [alerty.klioba.com](https://alerty.klioba.com). You do not upload files by hand.

To check that the committed pages match the Markdown, run `python3 -I scripts/build_blog.py --check`.
