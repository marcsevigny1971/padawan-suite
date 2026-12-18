/* =====================================================================
   PADAWAN — Ma carte branchée en USB  (Arduino Uno, Nano, Mega…)
   ---------------------------------------------------------------------
   RIEN À REMPLIR : téléverse ce croquis tel quel, c'est tout !
     1. Arduino IDE > Outils > Carte : choisis ta carte (ex. « Arduino Uno »)
     2. Outils > Port : choisis celui qui apparaît quand tu branches la carte
     3. Clique la flèche ➜ (Téléverser)
     4. Ferme le « Moniteur série » de l'Arduino IDE (sinon Facteur ne peut pas écouter)

   Ce que fait la carte (elle parle avec des lignes « chose=valeur ») :
     - au démarrage                  → « bonjour=padawan »   (Facteur sait qu'elle est là)
     - quand tu appuies sur le bouton → « bouton=appui »
     - toutes les 10 secondes        → « mesure=0 à 1023 »  (ce que lit la broche A0)
     - si Facteur envoie « lumiere=ON / OFF / BASCULE » → elle allume ou éteint sa lumière

   Branchements (facultatifs : la petite lumière « L » de la carte marche toute seule) :
     - bouton : un fil sur la broche 5, l'autre fil sur GND   (pas de résistance)
     - lumière (LED + résistance 220 ohms) : broche 6 → GND
     - capteur (potentiomètre, capteur de lumière…) : A0
   ===================================================================== */

const int BROCHE_BOUTON  = 5;
const int BROCHE_LUMIERE = 6;
const int BROCHE_MESURE  = A0;
const long VITESSE = 9600;          // la même vitesse que dans Facteur (9600 par défaut)

bool lumiereAllumee = false;
bool boutonAvant = HIGH;
unsigned long dernierAppui = 0;
unsigned long derniereMesure = 0;
String ligneRecue = "";

void mettreLumiere(bool allumee) {
  lumiereAllumee = allumee;
  digitalWrite(BROCHE_LUMIERE, allumee ? HIGH : LOW);
  digitalWrite(LED_BUILTIN, allumee ? HIGH : LOW);
  Serial.println(allumee ? "lumiere_etat=ON" : "lumiere_etat=OFF");
}

// Une ligne complète est arrivée de Facteur, ex. « lumiere=ON »
void traiterLigne(String ligne) {
  ligne.trim();
  int egal = ligne.indexOf('=');
  if (egal < 0) return;
  String chose = ligne.substring(0, egal);
  String valeur = ligne.substring(egal + 1);
  valeur.toUpperCase();
  if (chose == "lumiere") {
    if (valeur == "ON" || valeur == "1")        mettreLumiere(true);
    else if (valeur == "OFF" || valeur == "0")  mettreLumiere(false);
    else if (valeur == "BASCULE")               mettreLumiere(!lumiereAllumee);
  }
}

void setup() {
  Serial.begin(VITESSE);
  pinMode(BROCHE_BOUTON, INPUT_PULLUP);
  pinMode(BROCHE_LUMIERE, OUTPUT);
  pinMode(LED_BUILTIN, OUTPUT);
  Serial.println("bonjour=padawan");
}

void loop() {
  // 1) Le bouton (anti-rebond 300 ms)
  bool bouton = digitalRead(BROCHE_BOUTON);
  if (bouton == LOW && boutonAvant == HIGH && millis() - dernierAppui > 300) {
    dernierAppui = millis();
    Serial.println("bouton=appui");
  }
  boutonAvant = bouton;

  // 2) Une mesure toutes les 10 secondes
  if (millis() - derniereMesure > 10000) {
    derniereMesure = millis();
    Serial.print("mesure=");
    Serial.println(analogRead(BROCHE_MESURE));
  }

  // 3) Écouter Facteur (une ligne se termine par « Entrée »)
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') { traiterLigne(ligneRecue); ligneRecue = ""; }
    else if (c != '\r' && ligneRecue.length() < 60) ligneRecue += c;
  }
}
