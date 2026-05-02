"""Driver Python DIRECT pour capteur R503/R307/AS608."""

import serial
import time
import struct

class DirectFingerprint:
    """Contrôle direct du capteur sans ESP32."""
    
    FINGERPRINT_OK = 0x00
    FINGERPRINT_NOFINGER = 0x02
    FINGERPRINT_NOTFOUND = 0x09
    
    def __init__(self, port="COM3", baudrate=57600):
        self.port = port
        self.baudrate = baudrate
        self.address = 0xFFFFFFFF
        self.password = 0x00000000
        self.ser = None
        
    def connect(self):
        """Connexion série au capteur."""
        try:
            self.ser = serial.Serial(self.port, self.baudrate, timeout=2)
            time.sleep(0.5)
            
            if self.verify_password():
                print(f"✅ Capteur détecté sur {self.port}")
                return True
            else:
                print("❌ Pas de réponse du capteur")
                # Essaie un autre baudrate
                self.ser.close()
                for baud in [115200, 9600, 19200]:
                    print(f"Tentative {baud} bauds...")
                    self.baudrate = baud
                    self.ser = serial.Serial(self.port, baud, timeout=2)
                    time.sleep(0.5)
                    if self.verify_password():
                        print(f"✅ Capteur détecté à {baud} bauds")
                        return True
                    self.ser.close()
                return False
        except Exception as e:
            print(f"❌ Erreur: {e}")
            return False
    
    def _write_packet(self, packet_type, data):
        length = len(data) + 2
        packet = bytearray([0xEF, 0x01])
        packet += struct.pack('>I', self.address)
        packet.append(packet_type)
        packet += struct.pack('>H', length)
        packet += data
        
        checksum = packet_type + (length >> 8) + (length & 0xFF)
        for byte in data:
            checksum += byte
        packet += struct.pack('>H', checksum & 0xFFFF)
        
        self.ser.write(packet)
    
    def _read_packet(self):
        while True:
            b1 = self.ser.read(1)
            if not b1:
                raise TimeoutError("Le capteur n'a pas répondu (timeout).")
            if b1[0] != 0xEF:
                continue
            b2 = self.ser.read(1)
            if b2 and b2[0] == 0x01:
                break
        
        self.ser.read(4)  # Address
        packet_type = self.ser.read(1)[0]
        length_bytes = self.ser.read(2)
        length = struct.unpack('>H', length_bytes)[0]
        data = self.ser.read(length)
        
        return packet_type, data[:-2], data[-2:]
    
    def verify_password(self):
        data = bytearray([0x13])
        data += struct.pack('>I', self.password)
        self._write_packet(0x01, data)
        _, reply, _ = self._read_packet()
        return reply[0] == self.FINGERPRINT_OK
    
    def get_image(self):
        self._write_packet(0x01, bytearray([0x01]))
        _, reply, _ = self._read_packet()
        return reply[0]
    
    def image_2_tz(self, slot=1):
        self._write_packet(0x01, bytearray([0x02, slot]))
        _, reply, _ = self._read_packet()
        return reply[0]
    
    def search(self, slot=1):
        data = bytearray([0x04, slot])
        data += struct.pack('>H', 0)
        data += struct.pack('>H', 200)
        
        self._write_packet(0x01, data)
        _, reply, _ = self._read_packet()
        
        if reply[0] == self.FINGERPRINT_OK:
            finger_id = struct.unpack('>H', reply[1:3])[0]
            score = struct.unpack('>H', reply[3:5])[0]
            return True, finger_id, score
        return False, None, None
    
    def create_model(self):
        self._write_packet(0x01, bytearray([0x05]))
        _, reply, _ = self._read_packet()
        return reply[0]
    
    def store_model(self, slot, location):
        data = bytearray([0x06, slot])
        data += struct.pack('>H', location)
        self._write_packet(0x01, data)
        _, reply, _ = self._read_packet()
        return reply[0]
    
    def verify(self):
        """Vérifie une empreinte."""
        print("\n📸 Pose ton doigt...")
        
        while True:
            result = self.get_image()
            if result == self.FINGERPRINT_OK:
                print("✅ Doigt détecté")
                break
            elif result == self.FINGERPRINT_NOFINGER:
                time.sleep(0.1)
            else:
                print(f"❌ Erreur capture: {result}")
                return None
        
        if self.image_2_tz(1) != self.FINGERPRINT_OK:
            print("❌ Erreur conversion")
            return None
        
        print("🔍 Recherche...")
        found, finger_id, score = self.search(1)
        
        if found:
            print(f"✅ MATCH ! ID: {finger_id}, Score: {score}")
            return {"id": finger_id, "score": score}
        else:
            print("❌ Non reconnu")
            return None
    
    def enroll(self, location):
        """Enrôle une empreinte."""
        print(f"\n📝 Enrôlement position {location}")
        
        print("📸 Pose ton doigt (1/2)...")
        while self.get_image() != self.FINGERPRINT_OK:
            time.sleep(0.1)
        print("✅ Capture 1 OK")
        
        if self.image_2_tz(1) != self.FINGERPRINT_OK:
            return False
        
        print("✋ Retire ton doigt...")
        time.sleep(2)
        
        print("📸 Repose le doigt (2/2)...")
        while self.get_image() != self.FINGERPRINT_OK:
            time.sleep(0.1)
        print("✅ Capture 2 OK")
        
        if self.image_2_tz(2) != self.FINGERPRINT_OK:
            return False
        
        print("🔄 Création modèle...")
        if self.create_model() != self.FINGERPRINT_OK:
            return False
        
        print("💾 Sauvegarde...")
        if self.store_model(1, location) != self.FINGERPRINT_OK:
            return False
        
        print(f"✅ Enrôlement terminé !")
        return True
    
    def close(self):
        if self.ser:
            self.ser.close()


if __name__ == "__main__":
    print("=" * 50)
    print("TEST CAPTEUR D'EMPREINTE")
    print("=" * 50)
    
    fp = DirectFingerprint(port="COM3", baudrate=57600)
    
    if not fp.connect():
        print("\n⚠️ Connexion échouée")
        input("Appuie sur Entrée pour quitter...")
        exit(1)
    
    print("\n1. Enrôler")
    print("2. Vérifier")
    print("0. Quitter")
    
    while True:
        choice = input("\nChoix: ").strip()
        
        if choice == "1":
            loc = input("Position (1-200): ")
            fp.enroll(int(loc))
        elif choice == "2":
            fp.verify()
        elif choice == "0":
            break
    
    fp.close()