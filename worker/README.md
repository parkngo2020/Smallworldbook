# Livraison des livres après paiement (Cloudflare Worker)

Le site est statique (GitHub Pages) : il n'affiche que 3 pages d'extrait.
Le livre complet (PDF) est servi par ce petit serveur, uniquement après un paiement Stripe vérifié.

Parcours : bouton « Livre complet » → paiement Stripe → retour sur `merci.html` → le Worker vérifie la session auprès de Stripe → liens de téléchargement.

## 1. Cloudflare (gratuit)
1. Créer un compte sur https://dash.cloudflare.com (le stockage R2 demande une carte, avec un quota gratuit largement suffisant ici).
2. Sur votre ordinateur (Node 18+), dans le dossier `worker/` :
   ```
   npx wrangler login
   npx wrangler r2 bucket create petits-dodos-pdf
   ```

## 2. Notification Stripe (webhook, aucune clé Stripe à copier)
Stripe prévient le Worker à chaque paiement réussi ; le Worker note la commande dans le bucket (`orders/<session>.json`).
Stripe → Développeurs → Webhooks → ajouter un point de terminaison : URL `https://<votre-worker>.workers.dev/webhook`, événements `checkout.session.completed` et `checkout.session.async_payment_succeeded`.
Copiez le « secret de signature » (`whsec_...`) et ajoutez-le au Worker comme secret `WEBHOOK_SECRET` (`npx wrangler secret put WEBHOOK_SECRET`). Ne le mettez jamais dans GitHub.

## 3. Déployer et envoyer les PDF
```
npx wrangler deploy
chmod +x upload_pdfs.sh
./upload_pdfs.sh /chemin/vers/dossier-des-pdf
```
`deploy` affiche l'adresse du Worker, du type `https://petits-dodos-download.<votre-nom>.workers.dev`.

## 4. Brancher le site
Dans le dépôt, remplir `data/payments.json` :
```json
{
  "book": "https://buy.stripe.com/eVq3cw4X6ffbg13dtl0oM00",
  "pack": "https://buy.stripe.com/7sY8wQ1KUaYV9CFdtl0oM01",
  "worker": "https://petits-dodos-download.<votre-nom>.workers.dev"
}
```
Tant que ce fichier est `{}`, le site affiche « Achat bientôt disponible » : aucun paiement n'est possible.
Activez aussi GitHub Pages (Settings → Pages → branche `main`, dossier racine) pour que `merci.html` existe.

## 5. Test
Faites un vrai achat à 1,99 € (le compte Stripe est en mode réel), vérifiez le téléchargement, puis remboursez-vous dans Stripe.

## Sécurité
- Le Worker ne livre un fichier que si la commande est enregistrée par un webhook signé Stripe, issue de ces deux liens de paiement, et si le fichier correspond au livre acheté (ou aux 5 livres du pack).
- Les PDF sont dans un bucket R2 privé.
