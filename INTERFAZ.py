import tkinter as tk
from tkinter import ttk, scrolledtext
import serial
import serial.tools.list_ports
import threading
import queue
import time
import re
from collections import deque

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

import tkintermapview

APP_TITLE = "ESTACIÓN TERRENA  v1.0"
MAX_POINTS = 100


class SerialReader(threading.Thread):
    def __init__(self, port, baud, data_queue, stop_event):
        super().__init__(daemon=True)
        self.port = port
        self.baud = baud
        self.data_queue = data_queue
        self.stop_event = stop_event
        self.ser = None

    def run(self):
        try:
            self.ser = serial.Serial(self.port, self.baud, timeout=1)
        except Exception as e:
            self.data_queue.put(("error", str(e)))
            return

        bloque = {}
        while not self.stop_event.is_set():
            try:
                line = self.ser.readline().decode(errors="ignore").strip()
            except Exception as e:
                self.data_queue.put(("error", str(e)))
                break

            if not line:
                continue

            if "DATOS RECIBIDOS" in line:
                bloque = {}
                continue

            m = re.search(r"temperatura es:\s*(-?\d+)", line)
            if m:
                bloque["temperatura"] = int(m.group(1)); continue

            m = re.search(r"Humedad es:\s*(-?\d+)", line)
            if m:
                bloque["humedad"] = int(m.group(1)); continue

            m = re.search(r"presión es:\s*(-?[\d.]+)", line)
            if m:
                bloque["presion"] = float(m.group(1)); continue

            m = re.search(r"altitud es:\s*(-?\d+)", line)
            if m:
                bloque["altitud"] = int(m.group(1)); continue

            m = re.search(r"Aceleración \[x y z\]:\s*(-?\d+)\s+(-?\d+)\s+(-?\d+)", line)
            if m:
                bloque["ax1"] = int(m.group(1))
                bloque["ay1"] = int(m.group(2))
                bloque["az1"] = int(m.group(3))
                continue

            m = re.search(r"RPM es:\s*(-?[\d.]+)", line)
            if m:
                bloque["rpm"] = float(m.group(1)); continue

            m = re.search(r"Latitud:\s*(-?[\d.]+)", line)
            if m:
                bloque["latitud"] = float(m.group(1)); continue

            m = re.search(r"Longitud:\s*(-?[\d.]+)", line)
            if m:
                bloque["longitud"] = float(m.group(1))
                self.data_queue.put(("data", dict(bloque)))
                bloque = {}
                continue

    def stop(self):
        self.stop_event.set()
        if self.ser and self.ser.is_open:
            self.ser.close()


class EstacionTerrena(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1080x760")
        self.configure(bg="#eef2f7")

        self.data_queue = queue.Queue()
        self.stop_event = threading.Event()
        self.reader_thread = None
        self.connected = False

        self.t0 = None
        self.tiempos = deque(maxlen=MAX_POINTS)
        self.temperaturas = deque(maxlen=MAX_POINTS)
        self.humedades = deque(maxlen=MAX_POINTS)
        self.presiones = deque(maxlen=MAX_POINTS)
        self.last_altitud = None

        # Apogeo
        self.apogeo = None
        self.altitud_cero = None

        # GPS
        self.gps_marker = None
        self.gps_path_points = []
        self.gps_path_line = None

        self._build_header()
        self._build_tabs()

        self.after(150, self._poll_queue)

    def _build_header(self):
        header = tk.Frame(self, bg="#1c2b4a", height=50)
        header.pack(fill="x", side="top")
        tk.Label(header, text="🚀 ESTACIÓN TERRENA   v1.0", bg="#1c2b4a", fg="white",
                 font=("Segoe UI", 13, "bold")).pack(side="left", padx=15, pady=10)
        self.mision_var = tk.StringVar(value="Misión: PRUEBA-01")
        self.tiempo_mision_var = tk.StringVar(value="Tiempo de misión: T+ 00:00:00")
        tk.Label(header, textvariable=self.mision_var, bg="#1c2b4a", fg="white",
                 font=("Segoe UI", 10)).pack(side="left", padx=20)
        tk.Label(header, textvariable=self.tiempo_mision_var, bg="#1c2b4a", fg="white",
                 font=("Segoe UI", 10)).pack(side="left", padx=20)

    def _build_tabs(self):
        style = ttk.Style(self)
        style.theme_use("default")
        style.configure("TNotebook.Tab", font=("Segoe UI", 10, "bold"), padding=(15, 8))

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=8)

        self.tab_comms = tk.Frame(self.notebook, bg="#eef2f7")
        self.tab_mapa = tk.Frame(self.notebook, bg="#eef2f7")

        self.notebook.add(self.tab_comms, text="📡 COMUNICACIONES")
        self.notebook.add(self.tab_mapa, text="🗺️ MAPA GPS")

        self._build_comms_tab(self.tab_comms)
        self._build_mapa_tab(self.tab_mapa)

    # Pestaña: Comunicaciones
    def _build_comms_tab(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.columnconfigure(1, weight=2)
        parent.columnconfigure(2, weight=1)
        parent.rowconfigure(0, weight=1)

        col1 = tk.LabelFrame(parent, text="Control y Estado", bg="#eef2f7", font=("Segoe UI", 10, "bold"))
        col1.grid(row=0, column=0, sticky="nsew", padx=5, pady=5)

        tk.Label(col1, text="Etapa Actual", bg="#eef2f7", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(10, 0))
        self.etapa_strvar = tk.StringVar(value="EN ESPERA")
        tk.Label(col1, textvariable=self.etapa_strvar, bg="#dbe6f5", relief="solid", bd=1,
                 font=("Segoe UI", 10, "bold")).pack(padx=10, pady=5, fill="x")

        tk.Label(col1, text="Estado:", bg="#eef2f7", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(10, 0))
        self.estado_strvar = tk.StringVar(value="Sin datos")
        tk.Label(col1, textvariable=self.estado_strvar, bg="#dbe6f5", relief="solid", bd=1).pack(padx=10, pady=5, fill="x")

        ttk.Separator(col1).pack(fill="x", pady=10)
        tk.Label(col1, text="Altura actual (desde plataforma)", bg="#eef2f7",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10)
        self.altura_actual_var = tk.StringVar(value="-.- m")
        tk.Label(col1, textvariable=self.altura_actual_var, bg="#dbe6f5", relief="solid", bd=1,
                 font=("Segoe UI", 10, "bold")).pack(padx=10, pady=5, fill="x")

        tk.Label(col1, text="Apogeo", bg="#eef2f7", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(5, 0))
        self.apogeo_var = tk.StringVar(value="-.- m")
        tk.Label(col1, textvariable=self.apogeo_var, bg="#f7e6b0", relief="solid", bd=1,
                 font=("Segoe UI", 10, "bold")).pack(padx=10, pady=5, fill="x")

        ttk.Button(col1, text="Calibrar altitud cero (plataforma)",
                   command=self.calibrar_altitud_cero).pack(padx=10, pady=(0, 5), fill="x")

        ttk.Separator(col1).pack(fill="x", pady=10)
        tk.Label(col1, text="Comandos y Control", bg="#eef2f7", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10)

        btn_frame = tk.Frame(col1, bg="#eef2f7")
        btn_frame.pack(padx=10, pady=5, fill="x")
        ttk.Button(btn_frame, text="Guardar datos", command=self.guardar_datos).grid(row=0, column=0, padx=3, pady=3, sticky="ew")
        ttk.Button(btn_frame, text="Reset gráficas", command=self.reset_graficas).grid(row=0, column=1, padx=3, pady=3, sticky="ew")
        btn_frame.columnconfigure(0, weight=1)
        btn_frame.columnconfigure(1, weight=1)

        ttk.Separator(col1).pack(fill="x", pady=10)
        tk.Label(col1, text="Registro (Hora | Estado | Mensaje)", bg="#eef2f7",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10)

        self.tree_log = ttk.Treeview(col1, columns=("hora", "estado", "mensaje"), show="headings", height=8)
        self.tree_log.heading("hora", text="Hora")
        self.tree_log.heading("estado", text="Estado")
        self.tree_log.heading("mensaje", text="Mensaje")
        self.tree_log.column("hora", width=60)
        self.tree_log.column("estado", width=70)
        self.tree_log.column("mensaje", width=140)
        self.tree_log.pack(padx=10, pady=5, fill="both", expand=True)

        col2 = tk.LabelFrame(parent, text="Datos", bg="#eef2f7", font=("Segoe UI", 10, "bold"))
        col2.grid(row=0, column=1, sticky="nsew", padx=5, pady=5)

        valores = tk.Frame(col2, bg="#eef2f7")
        valores.pack(fill="x", padx=10, pady=5)

        self.val_vars = {}
        etiquetas = [
            ("Temperatura", "temperatura", "°C"), ("Humedad", "humedad", "%"),
            ("Presión", "presion", "Pa"), ("Altitud", "altitud", "m"),
            ("Acel. X", "ax1", "m/s²"), ("Acel. Y", "ay1", "m/s²"),
            ("Acel. Z", "az1", "m/s²"),
            ("Latitud", "latitud", "°"), ("Longitud", "longitud", "°"),
            ("RPM", "rpm", "rpm"),
        ]
        for i, (etiqueta, key, unidad) in enumerate(etiquetas):
            r, c = divmod(i, 3)
            frame = tk.Frame(valores, bg="#eef2f7")
            frame.grid(row=r, column=c, sticky="w", padx=8, pady=4)
            tk.Label(frame, text=f"{etiqueta}:", bg="#eef2f7", font=("Segoe UI", 9)).pack(side="left")
            var = tk.StringVar(value="-.-")
            self.val_vars[key] = var
            tk.Label(frame, textvariable=var, bg="#eef2f7", font=("Segoe UI", 9, "bold")).pack(side="left", padx=4)
            tk.Label(frame, text=unidad, bg="#eef2f7", font=("Segoe UI", 8)).pack(side="left")

        self.fig = Figure(figsize=(5, 7), dpi=90)
        self.ax_temp = self.fig.add_subplot(311)
        self.ax_hum = self.fig.add_subplot(312)
        self.ax_pres = self.fig.add_subplot(313)
        self.ax_temp.set_title("Temperatura vs Tiempo", fontsize=9)
        self.ax_temp.set_xlabel("Tiempo (s)", fontsize=8)
        self.ax_temp.set_ylabel("Temp. (°C)", fontsize=8)
        self.line_temp, = self.ax_temp.plot([], [], color="#1c2b4a")
        self.ax_hum.set_title("Humedad vs Tiempo", fontsize=9)
        self.ax_hum.set_xlabel("Tiempo (s)", fontsize=8)
        self.ax_hum.set_ylabel("Humedad (%)", fontsize=8)
        self.line_hum, = self.ax_hum.plot([], [], color="#2471a3")
        self.ax_pres.set_title("Presión vs Tiempo", fontsize=9)
        self.ax_pres.set_xlabel("Tiempo (s)", fontsize=8)
        self.ax_pres.set_ylabel("Presión (Pa)", fontsize=8)
        self.line_pres, = self.ax_pres.plot([], [], color="#c0392b")
        self.fig.tight_layout()

        self.canvas = FigureCanvasTkAgg(self.fig, master=col2)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=5, pady=5)

        col3 = tk.LabelFrame(parent, text="Comunicación", bg="#eef2f7", font=("Segoe UI", 10, "bold"))
        col3.grid(row=0, column=2, sticky="nsew", padx=5, pady=5)

        tk.Label(col3, text="Selecciona puerto:", bg="#eef2f7", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(10, 0))
        port_frame = tk.Frame(col3, bg="#eef2f7")
        port_frame.pack(fill="x", padx=10, pady=5)
        self.port_var = tk.StringVar()
        self.port_combo = ttk.Combobox(port_frame, textvariable=self.port_var, state="readonly")
        self.port_combo.pack(side="left", fill="x", expand=True)
        ttk.Button(port_frame, text="⟳", width=3, command=self.refrescar_puertos).pack(side="left", padx=3)

        tk.Label(col3, text="Baud rate:", bg="#eef2f7", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(5, 0))
        self.baud_var = tk.StringVar(value="9600")
        ttk.Combobox(col3, textvariable=self.baud_var, values=["9600", "19200", "38400", "57600", "115200"],
                     state="readonly").pack(fill="x", padx=10, pady=5)

        self.connect_btn = ttk.Button(col3, text="Conectar", command=self.toggle_conexion)
        self.connect_btn.pack(fill="x", padx=10, pady=10)

        tk.Label(col3, text="Estado de enlace:", bg="#eef2f7", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10)
        self.estado_enlace_var = tk.StringVar(value="Desconectado")
        self.estado_enlace_label = tk.Label(col3, textvariable=self.estado_enlace_var, bg="#f5c6c6",
                                             relief="solid", bd=1, font=("Segoe UI", 9, "bold"))
        self.estado_enlace_label.pack(fill="x", padx=10, pady=5)

        tk.Label(col3, text="Mensajes:", bg="#eef2f7", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(10, 0))
        self.mensajes_txt = scrolledtext.ScrolledText(col3, height=15, font=("Consolas", 8))
        self.mensajes_txt.pack(fill="both", expand=True, padx=10, pady=5)

        self.refrescar_puertos()

    # Pestaña: Mapa GPS
    def _build_mapa_tab(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        info_frame = tk.Frame(parent, bg="#eef2f7")
        info_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=10)
        tk.Label(info_frame, text="Posición GPS actual:", bg="#eef2f7",
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        self.gps_coord_var = tk.StringVar(value="Sin datos")
        tk.Label(info_frame, textvariable=self.gps_coord_var, bg="#eef2f7",
                 font=("Segoe UI", 10)).pack(side="left", padx=10)

        ttk.Button(info_frame, text="Centrar en última posición",
                   command=self.centrar_mapa).pack(side="right", padx=10)
        ttk.Button(info_frame, text="Limpiar trayectoria",
                   command=self.limpiar_trayectoria).pack(side="right")

        self.map_widget = tkintermapview.TkinterMapView(parent, corner_radius=0)
        self.map_widget.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        # Posición inicial por defecto
        self.map_widget.set_position(19.6289, -99.1146)
        self.map_widget.set_zoom(14)

    def calibrar_altitud_cero(self):
        """Fija la altitud actual del sensor como el nivel 0 (plataforma de lanzamiento)."""
        if self.last_altitud is not None:
            self.altitud_cero = self.last_altitud
            self.apogeo = 0.0
            self.apogeo_var.set("0.00 m")
            self.altura_actual_var.set("0.00 m")
            self.log_mensaje(f"Altitud cero calibrada en {self.altitud_cero} m (lectura de sensor).")
        else:
            self.log_mensaje("No se puede calibrar: aún no se recibe altitud del cohete.")

    def centrar_mapa(self):
        if self.gps_path_points:
            lat, lon = self.gps_path_points[-1]
            self.map_widget.set_position(lat, lon)

    def limpiar_trayectoria(self):
        self.gps_path_points = []
        if self.gps_path_line:
            self.gps_path_line.delete()
            self.gps_path_line = None
        self.log_mensaje("Trayectoria GPS reiniciada.")

    # Conexión serie
    def refrescar_puertos(self):
        puertos = [p.device for p in serial.tools.list_ports.comports()]
        self.port_combo["values"] = puertos
        if puertos:
            self.port_var.set(puertos[0])

    def toggle_conexion(self):
        if not self.connected:
            puerto = self.port_var.get()
            baud = int(self.baud_var.get())
            if not puerto:
                self.log_mensaje("No se seleccionó ningún puerto.")
                return
            self.stop_event = threading.Event()
            self.reader_thread = SerialReader(puerto, baud, self.data_queue, self.stop_event)
            self.reader_thread.start()
            self.connected = True
            self.connect_btn.config(text="Desconectar")
            self.estado_enlace_var.set("Conectado")
            self.estado_enlace_label.config(bg="#c8f0c8")
            self.t0 = time.time()
            self.altitud_cero = None
            self.apogeo = None
            self.apogeo_var.set("-.- m")
            self.altura_actual_var.set("-.- m")
            self.log_mensaje(f"Conectado a {puerto} @ {baud} baudios")
            self.log_mensaje("La altitud cero se calibrará con la primera lectura (o usa el botón para calibrarla manualmente).")
        else:
            self.stop_event.set()
            if self.reader_thread:
                self.reader_thread.stop()
            self.connected = False
            self.connect_btn.config(text="Conectar")
            self.estado_enlace_var.set("Desconectado")
            self.estado_enlace_label.config(bg="#f5c6c6")
            self.log_mensaje("Desconectado.")

    def guardar_datos(self):
        nombre = f"vuelo_{time.strftime('%Y%m%d_%H%M%S')}.csv"
        try:
            with open(nombre, "w", encoding="utf-8") as f:
                f.write("tiempo,temperatura,humedad,presion\n")
                for t, temp, hum, pres in zip(self.tiempos, self.temperaturas, self.humedades, self.presiones):
                    f.write(f"{t:.2f},{temp},{hum},{pres}\n")
            self.log_mensaje(f"Datos guardados en {nombre}")
        except Exception as e:
            self.log_mensaje(f"Error guardando datos: {e}")

    def reset_graficas(self):
        self.tiempos.clear()
        self.temperaturas.clear()
        self.humedades.clear()
        self.presiones.clear()
        self.t0 = time.time()
        self.apogeo = None
        self.altitud_cero = None
        self.apogeo_var.set("-.- m")
        self.altura_actual_var.set("-.- m")
        self._redibujar_graficas()
        self.log_mensaje("Gráficas reiniciadas.")

    def _poll_queue(self):
        try:
            while True:
                tipo, payload = self.data_queue.get_nowait()
                if tipo == "data":
                    self._procesar_datos(payload)
                elif tipo == "error":
                    self.log_mensaje(f"[ERROR] {payload}")
        except queue.Empty:
            pass

        if self.t0:
            elapsed = time.time() - self.t0
            h = int(elapsed // 3600)
            m = int((elapsed % 3600) // 60)
            s = int(elapsed % 60)
            self.tiempo_mision_var.set(f"Tiempo de misión: T+ {h:02d}:{m:02d}:{s:02d}")

        self.after(150, self._poll_queue)

    def _procesar_datos(self, d):
        for key, var in self.val_vars.items():
            if key in d:
                valor = d[key]
                var.set(f"{valor:.2f}" if isinstance(valor, float) else str(valor))

        if "altitud" in d:
            altitud = d["altitud"]

            if self.altitud_cero is None:
                self.altitud_cero = altitud
                self.log_mensaje(f"Altitud cero autocalibrada en {altitud} m (primera lectura).")

            altura_relativa = altitud - self.altitud_cero
            self.altura_actual_var.set(f"{altura_relativa:.2f} m")

            if self.apogeo is None or altura_relativa > self.apogeo:
                self.apogeo = altura_relativa
                self.apogeo_var.set(f"{self.apogeo:.2f} m")

            if self.last_altitud is not None:
                if altitud > self.last_altitud + 0.5:
                    self.etapa_strvar.set("ASCENSO")
                elif altitud < self.last_altitud - 0.5:
                    self.etapa_strvar.set("DESCENSO")
                else:
                    self.etapa_strvar.set("ESTABLE")
            self.last_altitud = altitud

        if "temperatura" in d:
            t = time.time() - (self.t0 or time.time())
            self.tiempos.append(t)
            self.temperaturas.append(d["temperatura"])
        if "humedad" in d:
            self.humedades.append(d["humedad"])
        if "presion" in d:
            self.presiones.append(d["presion"])

        if "latitud" in d and "longitud" in d:
            lat, lon = d["latitud"], d["longitud"]
            self.gps_coord_var.set(f"Lat {lat:.6f}, Lon {lon:.6f}")

            if self.gps_marker is None:
                self.gps_marker = self.map_widget.set_marker(lat, lon, text="Cohete")
            else:
                self.gps_marker.set_position(lat, lon)

            self.map_widget.set_position(lat, lon)
            self.gps_path_points.append((lat, lon))

            if len(self.gps_path_points) > 1:
                if self.gps_path_line:
                    self.gps_path_line.delete()
                self.gps_path_line = self.map_widget.set_path(self.gps_path_points)

        self.estado_strvar.set("Datos recibidos correctamente")

        hora = time.strftime("%H:%M:%S")
        self.tree_log.insert("", "end", values=(hora, self.etapa_strvar.get(), "Paquete recibido"))
        if len(self.tree_log.get_children()) > 200:
            self.tree_log.delete(self.tree_log.get_children()[0])

        self._redibujar_graficas()

    def _redibujar_graficas(self):
        self.line_temp.set_data(list(self.tiempos), list(self.temperaturas))
        self.ax_temp.relim()
        self.ax_temp.autoscale_view()
        self.line_hum.set_data(list(self.tiempos), list(self.humedades))
        self.ax_hum.relim()
        self.ax_hum.autoscale_view()
        self.line_pres.set_data(list(self.tiempos), list(self.presiones))
        self.ax_pres.relim()
        self.ax_pres.autoscale_view()
        self.canvas.draw_idle()

    def log_mensaje(self, texto):
        hora = time.strftime("%H:%M:%S")
        self.mensajes_txt.insert("end", f"[{hora}] {texto}\n")
        self.mensajes_txt.see("end")


if __name__ == "__main__":
    app = EstacionTerrena()
    app.mainloop()