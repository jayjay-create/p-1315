"use strict";

// Everything that was typed reaches the page as text, never as markup.

const main = document.getElementById("main");

function el(tag, properties, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children.filter((child) => child !== null));
  return node;
}

function button(label, onclick, className = "") {
  return el("button", { type: "button", textContent: label, onclick, className });
}

function link(label, href, className = "") {
  return el("a", { textContent: label, href, className });
}

function notice(messages) {
  return el("div", { className: "notice", role: "alert" },
    ...messages.map((message) => el("p", { textContent: message })));
}

async function api(path, method = "GET", data = undefined) {
  let response;
  let answer;
  try {
    response = await fetch("api/" + path, {
      method,
      headers: data === undefined ? {} : { "Content-Type": "application/json" },
      body: data === undefined ? undefined : JSON.stringify(data),
    });
    answer = await response.json();
  } catch {
    throw { errors: ["Das Programm läuft nicht mehr. Starte die Urlaubskasse neu per Doppelklick."] };
  }
  if (!response.ok) throw answer;
  return answer;
}

// Shows what went wrong above the buttons of a form, or at the end of the page.
function fail(error, place) {
  if (!error.errors) console.error(error);
  const box = notice(error.errors || ["Da ist etwas schiefgegangen. Lade die Seite neu."]);
  main.querySelector(".notice.failure")?.remove();
  box.classList.add("failure");
  if (place) place.before(box);
  else main.append(box);
  box.scrollIntoView({ block: "nearest" });
}

function show(...children) {
  main.replaceChildren(...children.filter((child) => child !== null));
  window.scrollTo(0, 0);
}

function go(hash) {
  if (location.hash === hash) route();
  else location.hash = hash;
}

function listPage(data) {
  const damaged = data.damaged.length
    ? notice([
        "Diese Dateien sind beschädigt und werden nicht angezeigt. Sie wurden nicht verändert:",
        data.damaged.join(", "),
        "Ordner: " + data.folder,
      ])
    : null;
  const rows = data.settlements.map((settlement) =>
    el("li", {},
      el("div", { className: "what" },
        link(settlement.title, "#/s/" + settlement.id),
        el("small", { textContent: `angelegt am ${settlement.created}: ${settlement.travellers.join(", ")}` }))));
  show(
    el("h1", { textContent: "Urlaubskasse" }),
    damaged,
    rows.length ? null : el("p", {
      textContent: "Noch gibt es keine Abrechnung. Lege mit dem Knopf eine für eure Reise an und gib die Namen ein.",
    }),
    el("div", { className: "actions" }, button("Neue Abrechnung", () => go("#/new"))),
    el("ul", {}, ...rows));
}

// A form whose button saves once and shows what is missing.
function form(fields, save, back) {
  const submit = el("button", { type: "submit", textContent: "Speichern" });
  const actions = el("div", { className: "actions" }, submit, button("Abbrechen", () => go(back), "quiet"));
  return el("form", {
    noValidate: true,
    autocomplete: "off",
    onsubmit: async (event) => {
      event.preventDefault();
      submit.disabled = true;
      try {
        await save();
      } catch (error) {
        fail(error, actions);
        submit.disabled = false;
      }
    },
  }, ...fields, actions);
}

function field(label, control) {
  return el("div", { className: "field" }, el("label", {}, label, control));
}

function newPage() {
  const title = el("input", { type: "text", name: "title" });
  const travellers = el("textarea", { name: "travellers", rows: 7 });
  show(
    el("h1", { textContent: "Neue Abrechnung" }),
    form(
      [field("Name der Reise", title), field("Wer ist dabei? (ein Name pro Zeile)", travellers)],
      async () => {
        const created = await api("settlements", "POST", {
          title: title.value,
          travellers: travellers.value.split("\n"),
        });
        go("#/s/" + created.id);
      },
      "#/"));
}

function namesPage(settlement) {
  const back = "#/s/" + settlement.id;
  const title = el("input", { type: "text", name: "title", value: settlement.title });
  const travellers = settlement.travellers.map((name) => el("input", { type: "text", value: name }));
  show(
    el("h1", { textContent: "Namen ändern" }),
    form(
      [
        field("Name der Reise", title),
        ...travellers.map((input, index) => field(`${index + 1}. Person`, input)),
      ],
      async () => {
        await api("settlements/" + settlement.id, "PUT", {
          title: title.value,
          travellers: travellers.map((input) => input.value),
        });
        go(back);
      },
      back));
}

async function copy(text, place) {
  try {
    await navigator.clipboard.writeText(text);
    place.textContent = "Kopiert. Jetzt in eine Nachricht einfügen.";
  } catch {
    place.replaceChildren(
      "Das Kopieren ging nicht. Markiere den Text und kopiere ihn selbst:",
      el("textarea", { className: "copy", readOnly: true, value: text }));
    place.querySelector("textarea").select();
  }
}

function settlementPage(settlement) {
  const base = "#/s/" + settlement.id;
  const empty = !settlement.entries.length;
  const cards = settlement.transfers.map((transfer) => {
    const amount = el("strong", { textContent: transfer.amount });
    amount.style.setProperty("--characters", transfer.amount.length);
    return el("div", { className: "card" },
      el("span", { textContent: `${transfer.from} schickt ${transfer.to}` }), amount);
  });
  let state = null;
  if (empty) state = "Noch ist nichts eingetragen. Trag mit dem Knopf ein, was bezahlt wurde.";
  else if (!cards.length) state = "Alle sind quitt. Niemand muss etwas überweisen.";

  const copied = el("p", { role: "status" });
  const rows = settlement.entries.map((entry) => {
    const remove = async () => {
      if (!confirm(`„${entry.heading}“ über ${entry.amount} löschen? Das lässt sich nicht zurücknehmen.`)) return;
      try {
        settlementPage(await api(`settlements/${settlement.id}/entries/${entry.id}`, "DELETE"));
      } catch (error) {
        fail(error);
      }
    };
    return el("li", {},
      el("div", { className: "what" }, entry.heading, el("small", { textContent: entry.detail })),
      el("strong", { textContent: entry.amount }),
      el("div", { className: "row-actions" },
        button("Ändern", () => go(`${base}/edit/${entry.id}`), "quiet small"),
        button("Löschen", remove, "quiet small")));
  });

  show(
    link("← Alle Abrechnungen", "#/", "back"),
    el("h1", { textContent: cards.length ? `${settlement.title}: so seid ihr quitt` : settlement.title }),
    cards.length ? el("div", { className: "cards" }, ...cards) : null,
    state ? el("p", { textContent: state }) : null,
    el("div", { className: "actions" },
      button("Ausgabe eintragen", () => go(base + "/expense")),
      button("Rückzahlung eintragen", () => go(base + "/repayment"), "quiet"),
      empty ? null : button("Text kopieren", () => copy(settlement.text, copied), "quiet"),
      button("Namen ändern", () => go(base + "/names"), "quiet")),
    copied,
    el("ul", {}, ...rows));
}

function choices(legend, type, name, names, checked) {
  const inputs = names.map((value) => el("input", { type, name, value, checked: checked.includes(value) }));
  const node = el("fieldset", { className: "field" },
    el("legend", { textContent: legend }),
    el("div", { className: "choices" },
      ...inputs.map((input) => el("label", {}, input, input.value))));
  return { node, values: () => inputs.filter((input) => input.checked).map((input) => input.value) };
}

function entryPage(settlement, type, entry) {
  const back = "#/s/" + settlement.id;
  const names = settlement.travellers;
  const amount = el("input", {
    type: "text", name: "amount", inputMode: "decimal", className: "amount",
    placeholder: "0,00", value: entry ? entry.typed : "",
  });
  const fields = [field("Betrag in Euro", amount)];
  let data;
  if (type === "expense") {
    const title = el("input", { type: "text", name: "title", value: entry ? entry.title : "" });
    const payer = choices("Wer hat bezahlt?", "radio", "payer", names, entry ? [entry.payer] : []);
    const participants = choices("Für wen?", "checkbox", "participants", names,
      entry ? entry.participants : names);
    fields.push(field("Wofür?", title), payer.node, participants.node);
    data = () => ({
      type, amount: amount.value, title: title.value,
      payer: payer.values()[0], participants: participants.values(),
    });
  } else {
    const from = choices("Wer hat zurückgegeben?", "radio", "from", names, entry ? [entry.from] : []);
    const to = choices("An wen?", "radio", "to", names, entry ? [entry.to] : []);
    fields.push(from.node, to.node);
    data = () => ({ type, amount: amount.value, from: from.values()[0], to: to.values()[0] });
  }
  const what = type === "expense" ? "Ausgabe" : "Rückzahlung";
  const path = `settlements/${settlement.id}/entries` + (entry ? "/" + entry.id : "");
  show(
    el("h1", { textContent: entry ? `${what} ändern` : `${what} eintragen` }),
    form(fields, async () => {
      await api(path, entry ? "PUT" : "POST", data());
      go(back);
    }, back));
  amount.focus();
}

let visit = 0;

async function route() {
  const current = ++visit;
  const [, page, id, action, entryId] = location.hash.split("/");
  try {
    if (page === "new") return newPage();
    const data = await api(page === "s" ? "settlements/" + id : "settlements");
    // A later click has already moved on.
    if (current !== visit) return;
    if (page !== "s") return listPage(data);
    if (action === "expense" || action === "repayment") return entryPage(data, action, null);
    if (action === "names") return namesPage(data);
    if (action === "edit") {
      const entry = data.entries.find((candidate) => candidate.id === entryId);
      if (entry) return entryPage(data, entry.type, entry);
    }
    settlementPage(data);
  } catch (error) {
    if (current !== visit) return;
    show(link("← Alle Abrechnungen", "#/", "back"));
    fail(error);
  }
}

window.addEventListener("hashchange", route);
route();
