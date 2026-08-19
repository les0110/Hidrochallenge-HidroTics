#include <SPI.h>
#include <nRF24L01.h>
#include <RF24.h>

RF24 radio(7, 9); // CE, CSN

const byte address[6] = "00001";

struct Data_Package {
  int temperatura;
  int humedad;
  float presion;
  float altitud;
  int ax1;
  int ay1;
  int az1;
  float rpm;
  float latitud;
  float longitud;
};

Data_Package data;

void setup() {
  Serial.begin(9600);

  radio.begin();
  radio.openReadingPipe(0, address);
  radio.setPALevel(RF24_PA_MIN);
  radio.startListening();
}

void loop() {
  if (radio.available()) {

    radio.read(&data, sizeof(Data_Package));

    Serial.print("La temperatura es: ");
    Serial.print(data.temperatura);
    Serial.println(" °C");

    Serial.print("La Humedad es: ");
    Serial.print(data.humedad);
    Serial.println(" %");

    Serial.print("La presión es: ");
    Serial.print(data.presion);
    Serial.println(" Pa");

    Serial.print("La altitud es: ");
    Serial.print(data.altitud);
    Serial.println(" m");

    Serial.print("Aceleración [x y z]: \t");
    Serial.print(data.ax1); Serial.print("  ");
    Serial.print(data.ay1); Serial.print("  ");
    Serial.print(data.az1);
    Serial.println();

    Serial.print("El RPM es: ");
    Serial.print(data.rpm, 2);
    Serial.println(" rpm");

    Serial.print("Latitud: ");
    Serial.println(data.latitud, 6);

    Serial.print("Longitud: ");
    Serial.println(data.longitud, 6);

    Serial.println();
  }

}