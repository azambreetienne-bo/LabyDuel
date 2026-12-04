LABY'DUEL – Version 0.2 – prototype multijoueur
================================================

JOUER SUR DEUX TELEPHONES (même réseau Wi-Fi)
1. Décompresser le ZIP sur un ordinateur connecté au même réseau.
2. Installer Python 3.8 ou plus récent si nécessaire (https://www.python.org/downloads/).
3. Sous Windows, double-cliquer sur LANCER_WINDOWS.bat. Sous macOS/Linux,
   ouvrir un terminal dans le dossier et exécuter : python3 server.py
4. Si Windows demande une autorisation pare-feu, autoriser Python sur les réseaux privés.
5. Ouvrir sur les deux téléphones l'adresse « Sur les téléphones » affichée par le serveur,
   par exemple http://192.168.1.25:8765 (utiliser votre propre adresse !).
6. Le premier choisit un pseudo et crée un salon, le second saisit le code et son pseudo.
7. Laisser le serveur ouvert pendant toute la partie. Ne pas utiliser localhost sur un téléphone.
   Si la connexion échoue, vérifier le Wi-Fi (pas de réseau invité isolé) et le pare-feu.

REGLES DE CETTE ADAPTATION
- Grille 6x6 / 20 murs ou 8x8 / 40 murs.
- Chaque joueur choisit départ et sortie et exactement le nombre de murs indiqué.
- Le serveur vérifie qu'un chemin existe. Les labyrinthes sont ensuite verrouillés.
- Premier joueur tiré au sort, puis départ alterné lors des revanches.
- Un passage libre permet de continuer. Un nouveau mur passe la main à l'adversaire.
- Les murs déjà connus ne peuvent pas être retentés. Le bord extérieur n'est pas un déplacement.
- Le premier à la sortie gagne. Les deux labyrinthes sont révélés à la fin.
- Les deux joueurs doivent accepter la revanche. Les parties sont sans chronomètre ni compte.
- Le bouton « Aléatoire » crée un labyrinthe valide si tu souhaites jouer immédiatement.

LIMITES / INTERNET
Cette version fonctionne avec un serveur Python léger, sans dépendance externe.
Elle n'est pas publiée sur Internet, ni sur Play Store / App Store. Le serveur stocke les
salons en mémoire : un redémarrage les efface ; expiration après 12 h d'inactivité.
Sur le même Wi-Fi, utiliser un navigateur. Les raccourcis d'écran d'accueil dépendent du
navigateur. Pour une véritable installation PWA et des parties à distance, héberger le
serveur sur un service Python avec HTTPS, un processus unique et un port défini via PORT.
Ne pas ouvrir directement le port de votre routeur sur Internet. L'application n'a pas été
audité pour un service public à grande échelle. Les jetons privés évitent de révéler le
labyrinthe adverse via l'API normale ; HTTPS est nécessaire sur un réseau non fiable.

FICHIERS : server.py (serveur), public/ (interface), LANCER_WINDOWS.bat.

VERSION 0.2 — MISE EN LIGNE SUR RENDER
Le lancement Windows reste inchangé. Pour publier :
1. Créer un dépôt GitHub privé « labyduel », initialisé avec un README.
2. Décompresser le ZIP. Dans le dossier labyduel, envoyer les fichiers et le dossier
   public/ à la racine du dépôt (ne pas envoyer le dossier labyduel lui-même).
3. Sur https://dashboard.render.com/, se connecter avec GitHub, puis New > Blueprint.
   Autoriser uniquement le dépôt labyduel, le sélectionner, puis vérifier que le
   service est de type Web Service et de plan Free avant de confirmer.
   Le fichier render.yaml configure le port automatiquement et les mises à jour.
   Variante New > Web Service : runtime Python, Build Command
   python -m pip install -r requirements.txt, Start Command python server.py,
   Instance Type Free, Health Check Path /health, Auto Deploy activé.
4. Une fois le déploiement réussi, ouvrir l'adresse HTTPS *.onrender.com affichée
   par Render sur les deux téléphones, même sur des réseaux différents.
5. Tester une partie et une revanche, en 6x6 puis en 8x8.

MISES A JOUR : conserver une copie locale pour tester. Envoyer seulement les versions
validées sur la branche principale GitHub ; Render redéploie automatiquement.
Les salons sont en mémoire et sont perdus lors d'un redémarrage ou d'une mise à jour.
Ne pas publier une mise à jour au milieu d'une partie. L'offre Free se met en veille
après 15 minutes sans trafic et le premier accès peut prendre environ une minute.
Ne pas choisir un service payant ni ajouter une base de données pour ce prototype.
Vérifier les quotas et conditions : https://render.com/docs/free
Le service est public, les salons sont protégés par un code et des jetons privés.
Pas d'audit de sécurité pour un usage public massif ; usage entre amis conseillé.
