# wordmark-domains dans ChatGPT

ChatGPT ne lance pas de commande sur ton ordinateur. Il appelle des outils
**MCP** sur une adresse **HTTPS publique**. Le principe :

1. lancer le serveur MCP de wordmark-domains en mode HTTP, sur ta machine ;
2. l'exposer en HTTPS par un tunnel ;
3. déclarer cette adresse dans ChatGPT comme serveur MCP personnalisé.

ChatGPT voit alors cinq outils : `setup_status`, `filter_words`,
`start_domain_search`, `get_screening` et `check_word`. Il génère lui-même les
mots du thème. Aucun outil ne vérifie les marques.

## 1. Le tunnel

N'importe quel tunnel HTTPS convient. Exemple avec Cloudflare, sans compte :

```bash
brew install cloudflared
cloudflared tunnel --url http://127.0.0.1:8765
# affiche une adresse du type https://<mots-au-hasard>.trycloudflare.com
```

Laisse ce terminal ouvert.

## 2. Le serveur

Dans un second terminal, avec un secret dans le chemin et l'hôte du tunnel
autorisé :

```bash
TOKEN=$(openssl rand -hex 16)
wordmark-domains mcp --http --port 8765 --path-token "$TOKEN" \
  --allowed-host <mots-au-hasard>.trycloudflare.com
echo "https://<mots-au-hasard>.trycloudflare.com/$TOKEN/mcp"
```

La dernière ligne est l'adresse à donner à ChatGPT.

## 3. Dans ChatGPT

OpenAI déplace et renomme souvent cette fonction (« Developer mode »,
« Connectors », « Apps », puis « Plugins » en 2026). Elle est aussi réservée à
certains abonnements. Cherche dans les réglages l'option qui permet
d'**ajouter un serveur MCP personnalisé**. Vérifie l'emplacement exact dans la
documentation d'OpenAI. Puis :

- URL : l'adresse en `/mcp` de l'étape 2 ;
- authentification : aucune (le secret du chemin en tient lieu) ;
- active le serveur dans la conversation.

Demande ensuite, par exemple : « Avec wordmark-domains, trouve des noms sur
le thème de la mer avec le .com et le .ai dispo. »

Si ton offre ChatGPT accepte les skills, tu peux aussi y importer le dossier
`skill/wordmark-domains`. Sa section 7 explique au modèle comment se servir des
outils MCP.

## Sécurité

- Toute personne qui connaît l'adresse complète peut lancer des requêtes
  depuis ta machine vers les registres et les pages de vente. Garde le secret
  pour toi.
- Arrête le tunnel (Ctrl-C) quand tu as fini. Une adresse `trycloudflare.com`
  change à chaque lancement.
- L'outil ne lit ni n'écrit rien d'autre que son cache
  (`~/.cache/wordmark-domains`), ses rapports (`~/wordmark-domains-runs`) et son
  dossier de configuration (`~/.config/wordmark-domains`). Les clés d'API se
  règlent sur cette machine (`wordmark-domains setup key NOM`), jamais dans
  ChatGPT ; redémarrer le serveur ensuite.

Pour un accès permanent sans ton ordinateur allumé, il faut héberger le
serveur (petite VM ou conteneur) derrière HTTPS. Ce n'est pas fourni ici.
