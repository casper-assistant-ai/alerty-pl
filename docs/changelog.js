// Alerty RCB — the changelog page: data/changelog.json, built by scripts/changelog.py from Conventional Commits.
"use strict";
const { $, h, getJSON, fmtStamp, bumpOf, changeGroups, t } = RCB;

// "21.11.2026, 21:32" in Warsaw time; the day only while the JSON predates the full stamp
function stampText(x) {
  const stamp = x.time ? fmtStamp(x.time) : "";
  if (stamp) return stamp;
  const [y, m, d] = x.date.split("-");
  return `${d}.${m}.${y}`;
}

function release(rel, prev, repo) {
  const kind = bumpOf(rel.version, prev);
  const head = h("h2", { id: rel.version ? "v" + rel.version : "niewydane" },
    rel.version ? h("span", { class: "ver mono", text: rel.version }) : h("span", { class: "ver", text: t("chg.unreleased") }),
    kind ? h("span", { class: "bump " + kind, text: t("chg.bump." + kind) }) : null,
    h("time", { class: "n mono", datetime: rel.time || rel.date, text: stampText(rel) }));
  const parts = [head];
  for (const { group, changes } of changeGroups(rel.changes)) {
    parts.push(h("h3", { text: t("chg.group." + group) }),
      h("ul", { class: "changes" }, ...changes.map((c) => h("li", {},
        c.scope ? h("span", { class: "scope mono", text: c.scope }) : null,
        h("span", { lang: "en", text: c.text }),
        h("time", { class: "when mono", datetime: c.time || c.date, text: stampText(c) }),
        h("a", { class: "sha mono", href: `${repo}/commit/${c.sha}`, text: c.sha })))));
  }
  return h("section", { class: "month release" }, ...parts);
}

async function main() {
  RCB.strip();
  const data = await getJSON("data/changelog.json");
  const rels = data.releases;
  const versions = rels.filter((r) => r.version).map((r) => r.version);
  $("#list").replaceChildren(...rels.map((r) => release(r, versions[versions.indexOf(r.version) + 1], data.repo)));
}

main().catch((e) => { $("#list").replaceChildren(h("p", { class: "month", text: t("chg.error", { msg: e.message }) })); });
