// The exchanges between Patrimoine and the owner's other apps, each asked once (wi-patrimoine-app-links). The kit's routes keep
// the answers (@hub/web-kit/links/node, mounted by src/app.ts); the engine asks them before each write and each read
// (src/patrimoine/links.py), with the same three words: who gives, who reads, the topic. No kit import here, so GitHub's CI
// reads this file on Node alone.
import type { Engine } from "./engine.ts";

export const APP = "patrimoine";

export const LINKS = [
  {
    from: "budget", to: APP, topic: "budget/mois", fromName: "Budget", toName: "Patrimoine",
    what: "vos totaux du mois (revenus, dépenses, épargne) ; aucune opération, aucun libellé, aucun compte",
  },
  {
    from: APP, to: "valeur-contre-cours", topic: "patrimoine/positions", fromName: "Patrimoine", toName: "Valeur contre cours",
    what: "les actions et les fonds de vos CTO et PEA, avec leur quantité et leur prix d'achat ; aucun nom de compte ni de personne",
  },
  {
    from: APP, to: "valeur-contre-cours", topic: "patrimoine/avoirs", fromName: "Patrimoine", toName: "Valeur contre cours",
    what: "vos cryptos et les espèces en attente sur vos CTO et PEA ; aucun solde bancaire, aucun nom de compte ni de personne",
  },
];

/** After a yes to what Patrimoine gives: `accounts` writes the files at once. After a no the kit has erased the file, and what
 * Patrimoine reads is read again by the page. */
export async function afterAnswer(engine: Engine, link: { from: string }, allowed: boolean): Promise<void> {
  if (!allowed || link.from !== APP) return;
  const res = await engine({ verb: "accounts", args: ["--offline"] });
  if (!res.ok) throw new Error(res.message);
}
