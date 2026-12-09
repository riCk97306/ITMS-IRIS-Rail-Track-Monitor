#include <Wire.h>

#define HMC_ADDR 0x1E 

// --- 1. ENTER YOUR CALIBRATION VALUES HERE ---
// (Replace these 0s with the numbers from Step 1)
const int offsetX = 77;  
const int offsetY = 7;  
const int offsetZ = -42;  

// --- PIN CONFIGURATION ---
const int hallPin = A0; 

volatile int circleCount = 0;
unsigned long lastPrintTime = 0;

void countRotation() {
  circleCount++;
}

void setup() {
  Serial.begin(115200);

  // Hall Sensor Setup
  pinMode(hallPin, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(hallPin), countRotation, FALLING);

  // I2C Setup
  Wire.setSCL(PB6);
  Wire.setSDA(PB7);
  Wire.begin();
  delay(100);

  // Initialize Compass
  Wire.beginTransmission(HMC_ADDR);
  Wire.write(0x02); 
  Wire.write(0x00); 
  Wire.endTransmission();
}

void loop() {
  if (millis() - lastPrintTime >= 50) {
    lastPrintTime = millis();

    int16_t raw_x = 0, raw_y = 0, raw_z = 0;

    Wire.beginTransmission(HMC_ADDR);
    Wire.write(0x03); 
    Wire.endTransmission();
    Wire.requestFrom(HMC_ADDR, 6);

    if (Wire.available() == 6) {
      uint8_t xhi = Wire.read(); uint8_t xlo = Wire.read();
      uint8_t mid_hi = Wire.read(); uint8_t mid_lo = Wire.read();
      uint8_t last_hi = Wire.read(); uint8_t last_lo = Wire.read();

      raw_x = (xhi << 8) | xlo;
      raw_y = (mid_hi << 8) | mid_lo;   
      raw_z = (last_hi << 8) | last_lo;
    }

    // --- 2. APPLY CALIBRATION ---
    // We subtract the offset to center the data at 0
    float cal_x = (raw_x - offsetX) / 1000.0;
    float cal_y = (raw_y - offsetY) / 1000.0;
    float cal_z = (raw_z - offsetZ) / 1000.0;

    // Send Data
    Serial.print(cal_x); Serial.print(",");
    Serial.print(cal_y); Serial.print(",");
    Serial.print(cal_z); Serial.print(",");
    Serial.println(circleCount);
  }
}