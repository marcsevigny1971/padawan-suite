/* =====================================================================
   PADAWAN — Ma carte Wi-Fi  (ESP8266 ou ESP32)
   ---------------------------------------------------------------------
   Ce croquis est DÉJÀ ÉCRIT. Tu remplis seulement 2 lignes :
       👉 1) le nom de ton Wi-Fi
       👉 2) le mot de passe de ton Wi-Fi
   (Le bouton « Créer mon croquis » de Facteur remplit le reste pour toi.)

   Ce que fait la carte :
     - quand tu appuies sur le bouton  → elle prévient Facteur  (« bouton = appui »)
     - toutes les 30 secondes          → elle envoie une mesure (« mesure = 0 à 1023 »)
     - quand Facteur lui dit « lumiere = ON / OFF / BASCULE » → elle allume ou éteint sa lumière

   Branchements (facultatifs : sans rien brancher, la petite lumière
   intégrée de la carte et le bouton « FLASH/BOOT » suffisent souvent) :
     - bouton : un fil sur D5 (ESP32 : broche 14), l'autre fil sur GND
     - lumière (LED + résistance 220 ohms) : D6 (ESP32 : broche 27) → GND
     - capteur (potentiomètre, lumière…) : A0 (ESP32 : broche 34)

   Avant de téléverser (une seule fois) :
     - Arduino IDE > Outils > Carte : choisis « NodeMCU 1.0 » ou « ESP32 Dev Module »
     - Croquis > Inclure une bibliothèque > Gérer les bibliothèques :
       cherche « PubSubClient » (de Nick O'Leary) et clique Installer
   ===================================================================== */

// 👉 1) Le nom de ton Wi-Fi (entre les guillemets) :
const char* WIFI_NOM = "Le nom de mon Wi-Fi";
// 👉 2) Le mot de passe de ton Wi-Fi (entre les guillemets) :
const char* WIFI_MOT_DE_PASSE = "mon mot de passe";

// ---------------------------------------------------------------------
// Déjà rempli par Facteur (bouton « Créer mon croquis ») — ne touche à rien.
const char* NOM_CARTE = "salon";                 // le petit nom de ta carte (sans espace)
const char* BOITE_AUX_LETTRES = "10.0.0.28";     // la « boîte aux lettres » = le Raspberry Pi
const int   BOITE_PORT = 1883;
// ---------------------------------------------------------------------
// À partir d'ici, rien à changer. Les curieux peuvent lire les commentaires !

#if defined(ESP8266)
  #include <ESP8266WiFi.h>
  const int BROCHE_BOUTON  = D5;
  const int BROCHE_LUMIERE = D6;
  const int BROCHE_MESURE  = A0;
  const bool LED_INTEGREE_INVERSEE = true;   // sur ESP8266, la petite lumière s'allume avec LOW
#elif defined(ESP32)
  #include <WiFi.h>
  const int BROCHE_BOUTON  = 14;
  const int BROCHE_LUMIERE = 27;
  const int BROCHE_MESURE  = 34;
  const bool LED_INTEGREE_INVERSEE = false;
  #ifndef LED_BUILTIN
    #define LED_BUILTIN 2
  #endif
#else
  #error "Ce croquis est pour une carte ESP8266 ou ESP32 (pour un Arduino USB, prends padawan_usb)."
#endif
#include <PubSubClient.h>

WiFiClient reseau;
PubSubClient boite(reseau);

bool lumiereAllumee = false;
bool boutonAvant = HIGH;
unsigned long dernierAppui = 0;
unsigned long derniereMesure = 0;
String canalBase;   // padawan/<NOM_CARTE>/

// Écrit un message dans la boîte aux lettres : padawan/<carte>/<chose> = valeur
void envoyer(const char* chose, String valeur, bool garder = false) {
  String canal = canalBase + chose;
  boite.publish(canal.c_str(), valeur.c_str(), garder);
  Serial.println("-> " + canal + " = " + valeur);
}

void mettreLumiere(bool allumee) {
  lumiereAllumee = allumee;
  digitalWrite(BROCHE_LUMIERE, allumee ? HIGH : LOW);
  digitalWrite(LED_BUILTIN, (allumee != LED_INTEGREE_INVERSEE) ? HIGH : LOW);
  envoyer("lumiere_etat", allumee ? "ON" : "OFF");
}

// Appelée quand Facteur nous envoie un message
void messageRecu(char* canal, byte* contenu, unsigned int taille) {
  String texte;
  for (unsigned int i = 0; i < taille; i++) texte += (char)contenu[i];
  texte.trim();
  String c = String(canal);
  Serial.println("<- " + c + " = " + texte);
  if (c.endsWith("/lumiere")) {
    texte.toUpperCase();
    if (texte == "ON" || texte == "1")          mettreLumiere(true);
    else if (texte == "OFF" || texte == "0")    mettreLumiere(false);
    else if (texte == "BASCULE")                mettreLumiere(!lumiereAllumee);
  }
}

void connecterWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.print("Connexion au Wi-Fi ");
  Serial.println(WIFI_NOM);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_NOM, WIFI_MOT_DE_PASSE);
  for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) {   // 20 secondes maximum
    delay(500);
    Serial.print(".");
  }
  Serial.println(WiFi.status() == WL_CONNECTED ? " OK !" : " pas encore (vérifie le nom et le mot de passe)");
}

void connecterBoite() {
  if (boite.connected() || WiFi.status() != WL_CONNECTED) return;
  String id = String("padawan-") + NOM_CARTE;
  String etat = canalBase + "etat";
  Serial.println("Connexion à la boîte aux lettres...");
  // « hors ligne » sera affiché tout seul si la carte s'éteint
  if (boite.connect(id.c_str(), etat.c_str(), 0, true, "hors ligne")) {
    envoyer("etat", "en ligne", true);
    boite.subscribe((canalBase + "lumiere").c_str());
    boite.subscribe((canalBase + "message").c_str());
    Serial.println("Connectée ! Facteur peut maintenant me parler.");
  } else {
    Serial.println("La boîte aux lettres ne répond pas encore (le Raspberry Pi est-il allumé ?)");
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(BROCHE_BOUTON, INPUT_PULLUP);   // pas besoin de résistance pour le bouton
  pinMode(BROCHE_LUMIERE, OUTPUT);
  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, LED_INTEGREE_INVERSEE ? HIGH : LOW);
  canalBase = String("padawan/") + NOM_CARTE + "/";
  boite.setServer(BOITE_AUX_LETTRES, BOITE_PORT);
  boite.setCallback(messageRecu);
  connecterWifi();
}

void loop() {
  static unsigned long dernierEssai = 0;
  if (!boite.connected() && millis() - dernierEssai > 5000) {   // nouvel essai toutes les 5 secondes
    dernierEssai = millis();
    connecterWifi();
    connecterBoite();
  }
  boite.loop();

  // Le bouton : on prévient Facteur à chaque appui (anti-rebond 300 ms)
  bool bouton = digitalRead(BROCHE_BOUTON);
  if (bouton == LOW && boutonAvant == HIGH && millis() - dernierAppui > 300) {
    dernierAppui = millis();
    envoyer("bouton", "appui");
  }
  boutonAvant = bouton;

  // Une mesure toutes les 30 secondes
  if (millis() - derniereMesure > 30000) {
    derniereMesure = millis();
    envoyer("mesure", String(analogRead(BROCHE_MESURE)));
  }
}
