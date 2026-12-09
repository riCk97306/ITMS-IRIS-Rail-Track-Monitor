#include <HardwareSerial.h>

#define MOTOR_PWM_PIN PA8 
#define HALL_SENSOR_PIN PA0 

// Use PA3(RX) and PA2(TX) for LiDAR
HardwareSerial LidarSerial(PA3, PA2);

int center_value = 2048; // Will be calibrated in setup
int threshold = 150;     // Sensitivity (Lower = more sensitive, Higher = less noise)
bool magnet_nearby = false;
unsigned long hall_count = 0;

void setup() {
  // MATCH PYTHON BAUD RATE
  Serial.begin(128000);     
  LidarSerial.begin(128000);
  
  pinMode(MOTOR_PWM_PIN, OUTPUT);
  pinMode(HALL_SENSOR_PIN, INPUT);

  analogWrite(MOTOR_PWM_PIN, 255); 

  // --- AUTO CALIBRATION ---
  // Take 50 readings to find the "zero" point of the sensor
  long sum = 0;
  for(int i=0; i<50; i++) {
    sum += analogRead(HALL_SENSOR_PIN);
    delay(10);
  }
  center_value = sum / 50;
  
  // Debug print (visible in Python console if connected)
  Serial.print("DEBUG: Center=");
  Serial.println(center_value);
}

void loop() {
  // 1. Forward LiDAR Data
  if (LidarSerial.available()) {
    Serial.write(LidarSerial.read());
  }

  // 2. Read Hall Sensor
  int current_val = analogRead(HALL_SENSOR_PIN);
  int diff = abs(current_val - center_value);

  // 3. Detect Magnet (Bipolar check - works for N or S pole)
  if (diff > threshold && !magnet_nearby) {
    magnet_nearby = true;
    hall_count++;
    
    // Send the tag exactly like this
    Serial.print("CNT:");
    Serial.println(hall_count);
  } 
  else if (diff < (threshold - 50) && magnet_nearby) {
    // Hysteresis: Only reset when magnet moves clearly away
    magnet_nearby = false;
  }
}