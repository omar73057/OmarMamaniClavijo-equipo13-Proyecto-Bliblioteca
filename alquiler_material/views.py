from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.models import User
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.db.models import F
from django.utils import timezone
from django.contrib import messages 

# Importamos los modelos
from .models import Material, Alquiler, Socio, Condicion
# Importamos TODOS los formularios (incluyendo el nuevo CondicionForm)
from .forms import SocioForm, MaterialForm, AlquilerForm, EditarAlquilerForm, CondicionForm

# -------------------- DECORADOR CUSTOM --------------------
def superuser_required(view_func):
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        if not request.user.is_superuser:
            messages.error(request, "No tienes permisos de administrador.")
            return redirect('lista_materiales')
        return view_func(request, *args, **kwargs)
    return wrapper

# -------------------- VISTAS GENERALES --------------------
def inicio(request):
    return render(request, 'comun/inicio.html')

def login_view(request):
    if request.method == 'POST':
        u = request.POST.get('username')
        p = request.POST.get('password')
        user = authenticate(request, username=u, password=p)
        if user:
            login(request, user)
            if user.is_superuser:
                return redirect('dashboard')
            return redirect('lista_materiales')
        else:
            messages.error(request, 'Usuario o contraseña incorrectos')
    return render(request,  'comun/login.html')

def logout_view(request):
    logout(request)
    return redirect('inicio')

def registro(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        if User.objects.filter(username=username).exists():
            messages.error(request, 'El usuario ya existe.')
            return render(request, 'comun/registro.html')

        form_socio = SocioForm(request.POST) 
        
        if form_socio.is_valid() and username and password:
            user = User.objects.create_user(username=username, password=password)
            socio = form_socio.save(commit=False)
            socio.user = user 
            socio.save()

            login(request, user)
            messages.success(request, '¡Registro exitoso!')
            return redirect('lista_materiales')
        else:
            messages.error(request, 'Error en los datos del formulario.')
    else:
        form_socio = SocioForm()

    return render(request, 'comun/registro.html', {'form': form_socio})

# -------------------- VISTAS ALQUILER (Usuarios) --------------------
@login_required
def lista_materiales(request):
    materiales = Material.objects.filter(cantidad__gt=0) 
    try:
        socio = Socio.objects.get(user=request.user)
    except Socio.DoesNotExist:
        socio = None 
        
    return render(request, 'socio/lista_materiales.html', {'materiales': materiales, 'socio': socio})

@login_required
def solicitar_material(request, material_id):
    socio = get_object_or_404(Socio, user=request.user)
    material = get_object_or_404(Material, id=material_id)

    if material.cantidad > 0:
        Alquiler.objects.create(
            socio=socio,
            material=material,
            fecha_prestamo=timezone.now(),
            estado=Alquiler.EstadoAlquiler.PRESTADO,
            multa=0
        )
        
        # Optimización F() para evitar errores de concurrencia
        material.cantidad = F('cantidad') - 1
        material.save()
        
        messages.success(request, f'Has alquilado: {material.nombre}')
    else:
        messages.error(request, 'Lo sentimos, ya no hay stock disponible.')

    return redirect('mis_alquileres')

@login_required
def mis_alquileres(request):
    socio = get_object_or_404(Socio, user=request.user)
    alquileres = Alquiler.objects.filter(socio=socio).select_related('material').order_by('-fecha_prestamo')
    return render(request, 'socio/mis_alquileres.html', {'alquileres': alquileres, 'socio': socio})

@login_required
def devolver_material(request, alquiler_id):
    socio = get_object_or_404(Socio, user=request.user)
    alquiler = get_object_or_404(Alquiler, id=alquiler_id, socio=socio)
    
    if alquiler.estado == Alquiler.EstadoAlquiler.DEVUELTO:
        messages.info(request, "Este material ya fue devuelto.")
        return redirect('mis_alquileres')

    condiciones = Condicion.objects.all()

    if request.method == 'POST':
        estado_fisico_id = request.POST.get('condicion')
        condicion_fisica = get_object_or_404(Condicion, id=estado_fisico_id)
        
        alquiler.condicion = condicion_fisica
        alquiler.estado = Alquiler.EstadoAlquiler.DEVUELTO
        alquiler.fecha_devolucion = timezone.now()

        dias_maximos = 7
        delta = alquiler.fecha_devolucion - alquiler.fecha_prestamo
        if delta.days > dias_maximos:
            alquiler.multa = (delta.days - dias_maximos) * 5
        
        alquiler.save()

        alquiler.material.cantidad = F('cantidad') + 1
        alquiler.material.save()

        messages.success(request, 'Material devuelto correctamente.')
        return redirect('mis_alquileres')

    return render(request, 'socio/devolver_material.html', {'alquiler': alquiler, 'condiciones': condiciones})

# -------------------- CRUD SUPERUSUARIO (DASHBOARD) --------------------

@superuser_required
def dashboard(request):
    # Calculamos estadísticas para mostrar en las tarjetas
    total_socios = Socio.objects.count()
    total_materiales = Material.objects.count()
    # Alquileres que están 'Prestado' o 'Mora'
    alquileres_activos = Alquiler.objects.exclude(estado=Alquiler.EstadoAlquiler.DEVUELTO).count()
    # Alquileres específicamente en mora
    en_mora = Alquiler.objects.filter(estado=Alquiler.EstadoAlquiler.MORA).count()

    context = {
        'total_socios': total_socios,
        'total_materiales': total_materiales,
        'alquileres_activos': alquileres_activos,
        'en_mora': en_mora
    }
    return render(request, 'administracion/dashboard.html', context)


# --- Gestión de Socios ---
@superuser_required
def lista_socios(request):
    socios = Socio.objects.all()
    return render(request, 'administracion/lista_socios.html', {'socios': socios})

@superuser_required
def crear_socio(request):
    if request.method == 'POST':
        form = SocioForm(request.POST)
        username = request.POST.get('username_manual')
        password = request.POST.get('password_manual')
        
        if form.is_valid() and username and password:
            user = User.objects.create_user(username=username, password=password)
            socio = form.save(commit=False)
            socio.user = user
            socio.save()
            messages.success(request, "Socio creado")
            return redirect('lista_socios')
    else:
        form = SocioForm()
    
    return render(request, 'administracion/form_socio.html', {'form': form, 'es_creacion': True})

@superuser_required
def editar_socio(request, pk):
    socio = get_object_or_404(Socio, pk=pk)
    if request.method == 'POST':
        form = SocioForm(request.POST, instance=socio)
        if form.is_valid():
            form.save()
            messages.success(request, "Socio actualizado")
            return redirect('lista_socios')
    else:
        form = SocioForm(instance=socio)
    return render(request, 'administracion/form_socio.html', {'form': form, 'socio': socio})

@superuser_required
def eliminar_socio(request, pk):
    socio = get_object_or_404(Socio, pk=pk)
    if request.method == 'POST':
        user = socio.user
        socio.delete()
        user.delete()
        messages.success(request, "Socio eliminado")
        return redirect('lista_socios')
    return render(request, 'administracion/confirmar_eliminar.html', {'obj': socio})

# --- Gestión de Materiales ---
@superuser_required
def lista_materiales_admin(request):
    materiales = Material.objects.all()
    return render(request, 'administracion/lista_materiales_admin.html', {'materiales': materiales})

@superuser_required
def crear_material(request):
    if request.method == 'POST':
        form = MaterialForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Material creado")
            return redirect('lista_materiales_admin')
    else:
        form = MaterialForm()
    return render(request, 'administracion/form_material.html', {'form': form})

@superuser_required
def editar_material(request, pk):
    material = get_object_or_404(Material, pk=pk)
    if request.method == 'POST':
        form = MaterialForm(request.POST, instance=material)
        if form.is_valid():
            form.save()
            messages.success(request, "Material actualizado")
            return redirect('lista_materiales_admin')
    else:
        form = MaterialForm(instance=material)
    return render(request, 'administracion/form_material.html', {'form': form, 'material': material})

@superuser_required
def eliminar_material(request, pk):
    material = get_object_or_404(Material, pk=pk)
    if request.method == 'POST':
        material.delete()
        messages.success(request, "Material eliminado")
        return redirect('lista_materiales_admin')
    return render(request, 'administracion/confirmar_eliminar.html', {'obj': material})

# --- Gestión de Alquileres (Admin) ---
@superuser_required
def lista_alquileres(request):
    alquileres = Alquiler.objects.select_related('socio', 'material').all().order_by('-fecha_prestamo')
    return render(request, 'administracion/lista_alquileres.html', {'alquileres': alquileres})

@superuser_required
def editar_alquiler(request, alquiler_id):
    alquiler = get_object_or_404(Alquiler, id=alquiler_id)
    
    if request.method == "POST":
        form = EditarAlquilerForm(request.POST, instance=alquiler)
        if form.is_valid():
            form.save()
            messages.success(request, "Alquiler actualizado")
            return redirect("lista_alquileres")
    else:
        form = EditarAlquilerForm(instance=alquiler)

    return render(request, "administracion/editar_alquiler.html", {
        "form": form,
        "alquiler": alquiler
    })

@superuser_required
def eliminar_alquiler(request, pk):
    alquiler = get_object_or_404(Alquiler, pk=pk)
    if request.method == 'POST':
        alquiler.delete()
        messages.success(request, "Alquiler eliminado")
        return redirect('lista_alquileres')
    return render(request, 'administracion/confirmar_eliminar.html', {'obj': alquiler})

# --- Gestión de Condiciones (ESTAS ERAN LAS QUE FALTABAN) ---

@superuser_required
def lista_condiciones(request):
    condiciones = Condicion.objects.all()
    return render(request, 'administracion/lista_condiciones.html', {'condiciones': condiciones})

@superuser_required
def crear_condicion(request):
    if request.method == 'POST':
        form = CondicionForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Condición creada")
            return redirect('lista_condiciones')
    else:
        form = CondicionForm()
    return render(request, 'administracion/form_condicion.html', {'form': form})

@superuser_required
def editar_condicion(request, pk):
    condicion = get_object_or_404(Condicion, pk=pk)
    if request.method == 'POST':
        form = CondicionForm(request.POST, instance=condicion)
        if form.is_valid():
            form.save()
            messages.success(request, "Condición actualizada")
            return redirect('lista_condiciones')
    else:
        form = CondicionForm(instance=condicion)
    return render(request, 'administracion/form_condicion.html', {'form': form, 'condicion': condicion})

@superuser_required
def eliminar_condicion(request, pk):
    condicion = get_object_or_404(Condicion, pk=pk)
    if request.method == 'POST':
        condicion.delete()
        messages.success(request, "Condición eliminada")
        return redirect('lista_condiciones')
    return render(request, 'administracion/confirmar_eliminar.html', {'obj': condicion})