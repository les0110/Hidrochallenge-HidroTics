//BME280
#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BME280.h>
Adafruit_BME280 bme;

//MPU6050
#include "I2Cdev.h"
#include "MPU6050.h"

MPU6050 sensor;
int ax, ay, az;
int gx, gy, gz;
float rpm = 0;

//Bibliotecas y variables para GPS NEO-6M
#include <SoftwareSerial.h>
#include <TinyGPS.h>

static const int RXPin = 4, TXPin = 3; //TX del GPS -> pin 4, RX del GPS -> pin 3
SoftwareSerial gpsSerial(RXPin, TXPin);
TinyGPS gps;

float latitud = 0;
float longitud = 0;

//Bibliotecas y variables de la antena
#include <SPI.h>
#include <nRF24L01.h>
#include <RF24.h>

RF24 radio(7, 9);

const byte address[6] = "00001";

struct Data_Package{
  int temperatura;
  int humedad;
  float presion;
  float altitud;
  int ax1;
  int ay1;
  int az1;
  float rpm;
  float lat;
  float lon;
};

Data_Package data;

void setup(){
  
  Serial.begin(9600);
  gpsSerial.begin(9600);

  //Lectura del sensor BME280
  if (!bme.begin(0x76)) {
    Serial.println("Sensor BME280 no detectado");
  }
  else
  {
    Serial.println("Sensor BME280 iniciado correctamente");
  }

  //Lectura del sensor MPU6050
  Wire.begin();
  sensor.initialize();

  if (sensor.testConnection()) Serial.println("Sensor MPU6050 iniciado correctamente");
  else Serial.println("Sensor MPU6050 no detectado");
  delay(2000);

  //Inicialización de la antena
  radio.begin();
  radio.openWritingPipe(address);
  radio.setPALevel(RF24_PA_MIN);
  radio.stopListening();

 
}

void loop()
{

  //Lectura de valores del sensor BME280
  //TEMPERATURA//
  Serial.print("Temperatura = ");
  Serial.print(bme.readTemperature());
  Serial.println(" C");

  //HUMEDAD//
  Serial.print("Humedad = ");
  Serial.print(bme.readHumidity());
  Serial.println(" %");

  //PRESIÓN//
  Serial.print("Presión = ");
  Serial.print(bme.readPressure());
  Serial.println(" Pa");

  //ALTITUD//
  Serial.print("Altitud = ");
  Serial.print(bme.readAltitude(1015)); //Presión a nivel del mar en hPa
  Serial.println(" metros");

  //Lectura de valores del sensor MPU6050 (aceleración)
  sensor.getAcceleration(&ax, &ay, &az);

  Serial.print("Aceleración [x y z] = \t");
  Serial.print(ax); Serial.print("  ");
  Serial.print(ay); Serial.print("  ");
  Serial.print(az); Serial.print("       ");
  Serial.println();

  //Lectura de velocidad angular (giroscopio) del MPU6050 (RPM)
  sensor.getRotation(&gx, &gy, &gz);

  // Sensibilidad por defecto del MPU6050 (rango ±250°/s): 131 LSB por °/s
  // Se usa el eje Z porque normalmente es el eje longitudinal del cohete (eje de giro/rotación)
  float velocidadAngular_dps = gz / 131.0;      // grados por segundo
  rpm = abs(velocidadAngular_dps) / 6.0;         // °/s -> RPM  ( *60s / 360° = /6 )

  Serial.print("RPM = ");
  Serial.print(rpm);
  Serial.println(" rpm");

  //Lectura del GPS NEO-6M
  bool gpsActualizado = false;
  while (gpsSerial.available() > 0){
    if (gps.encode(gpsSerial.read())){
      gpsActualizado = true;
    }
  }

  if (gpsActualizado){
    unsigned long edad;
    gps.f_get_position(&latitud, &longitud, &edad);
  }

  Serial.print("Latitud = ");
  Serial.print(latitud, 6);
  Serial.print("  Longitud = ");
  Serial.println(longitud, 6);
  Serial.println();

  //Paquete de datos
  data.temperatura = bme.readTemperature();
  data.humedad = bme.readHumidity();
  data.presion = bme.readPressure();
  data.altitud = bme.readAltitude(1015);
  data.ax1 = ax;
  data.ay1 = ay;
  data.az1 = az;
  data.rpm = rpm;        // NUEVO
  data.lat = latitud;
  data.lon = longitud;

  //Enviar datos a la antena
  radio.write(&data, sizeof(Data_Package));
  delay(2000);


  
}