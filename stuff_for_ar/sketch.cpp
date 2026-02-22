#include <Adafruit_Fingerprint.h>
#include <SoftwareSerial.h>

SoftwareSerial mySerial(2, 3);
Adafruit_Fingerprint finger = Adafruit_Fingerprint(&mySerial);

int currentSlot = 1;
const int MAX_SLOTS = 127; 

void setup() {
  Serial.begin(9600);
  delay(100);
  Serial.println("\n--- Ikeja Stake Remote-Wipe Scanner ---");

  finger.begin(57600);
  if (!finger.verifyPassword()) {
    Serial.println("Sensor not found!");
    while (1);
  }

  finger.getTemplateCount();
  currentSlot = finger.templateCount + 1;
  Serial.println("System Ready.");
}

void loop() {
  // Check for Remote Wipe Command from PC
  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    if (cmd == "WIPE") {
      Serial.println("COMMAND:Wiping Sensor Database...");
      finger.emptyDatabase();
      currentSlot = 1;
      Serial.println("Ready: Database Cleared.");
    }
  }

  Serial.println("Waiting for finger...");
  
  uint8_t p = FINGERPRINT_NOFINGER;
  // Non-blocking image check so we can still receive WIPE commands
  unsigned long start = millis();
  while (p != FINGERPRINT_OK && (millis() - start < 1000)) { 
    p = finger.getImage(); 
  }

  if (p != FINGERPRINT_OK) return;

  p = finger.image2Tz(1);
  if (p != FINGERPRINT_OK) return;

  p = finger.fingerFastSearch();
  if (p == FINGERPRINT_OK) {
    Serial.print("DATA:MATCH,");
    Serial.print(finger.fingerID);
    Serial.print(",");
    Serial.println(finger.confidence);
  } 
  else {
    if (currentSlot > MAX_SLOTS) {
        Serial.println("SIGNAL:OVERFLOW");
        finger.emptyDatabase();
        currentSlot = 1;
        delay(2000);
        return;
    }

    Serial.println("Enroll: New Person Detected...");
    delay(500);
    while (finger.getImage() != FINGERPRINT_OK);
    if (finger.image2Tz(2) == FINGERPRINT_OK && finger.createModel() == FINGERPRINT_OK) {
      if (finger.storeModel(currentSlot) == FINGERPRINT_OK) {
        finger.getModel();
        Serial.print("DATA:ENROLL,");
        Serial.print(currentSlot);
        Serial.print(",");
        uint32_t starttime = millis();
        int bRead = 0;
        while ((millis() - starttime) < 1000 && bRead < 534) {
          if (mySerial.available()) {
            uint8_t b = mySerial.read();
            if (b < 16) Serial.print("0");
            Serial.print(b, HEX);
            bRead++;
          }
        }
        Serial.println();
        currentSlot++;
      }
    }
  }
  Serial.println("Remove finger.");
  while (finger.getImage() != FINGERPRINT_NOFINGER);
  delay(1000);
}
