from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone

class Condicion(models.Model):
    nombre = models.CharField(max_length=50)

    def __str__(self):
        return self.nombre

class Socio(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    nombre = models.CharField(max_length=100)
    # Optimización: db_index=True ayuda a buscar más rápido por CI
    ci = models.CharField(max_length=20, unique=True, db_index=True)
    telefono = models.CharField(max_length=20, blank=True)
    direccion = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return self.nombre

class Material(models.Model):
    nombre = models.CharField(max_length=100)
    descripcion = models.TextField(blank=True)
    condicion = models.ForeignKey(Condicion, on_delete=models.SET_NULL, null=True)
    cantidad = models.IntegerField(default=1)

    def __str__(self):
        return self.nombre

class Alquiler(models.Model):
    # Definimos opciones fijas para evitar errores de texto
    class EstadoAlquiler(models.TextChoices):
        PRESTADO = 'Prestado', 'Prestado'
        DEVUELTO = 'Devuelto', 'Devuelto'
        MORA = 'Mora', 'En Mora'

    socio = models.ForeignKey(Socio, on_delete=models.CASCADE, related_name='alquileres')
    material = models.ForeignKey(Material, on_delete=models.CASCADE, related_name='alquileres')
    
    # Lógica: Se asigna la fecha actual automáticamente si no se provee una
    fecha_prestamo = models.DateTimeField(default=timezone.now) 
    fecha_devolucion = models.DateTimeField(null=True, blank=True)
    
    # Usamos choices y un valor por defecto
    estado = models.CharField(
        max_length=50, 
        choices=EstadoAlquiler.choices, 
        default=EstadoAlquiler.PRESTADO
    )
    
    multa = models.FloatField(default=0)
    condicion = models.ForeignKey(Condicion, on_delete=models.SET_NULL, null=True, blank=True)

    def __str__(self):
        return f"{self.socio.nombre} - {self.material.nombre} ({self.estado})"