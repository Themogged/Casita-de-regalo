import json
import os
import shutil
from io import StringIO
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.core.cache import cache
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.templatetags.static import static
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image
from unittest import mock

from .admin import CategoriaAdmin, GaleriaProductoFilter, ImagenProductoFilter, ProductoAdmin, VideoElaboracionAdmin
from .assistant_service import _serialize_catalog_context
from .forms import ProductoAdminForm
from .image_frames import generate_yellow_child_frame, slugify_filename
from .models import Categoria, Producto, ProductoImagen, VideoElaboracion
from .whatsapp import build_whatsapp_url


class ProductFrameTests(SimpleTestCase):
    def test_slugify_filename_normaliza_nombre_de_producto(self):
        self.assertEqual(
            slugify_filename('Caja Stitch cumplea\u00f1os deluxe'),
            'caja-stitch-cumpleanos-deluxe',
        )

    def test_generate_yellow_child_frame_crea_webp_vertical(self):
        temp_path = Path('.tmp-test-media') / 'product-frame'
        if temp_path.exists():
            shutil.rmtree(temp_path)
        temp_path.mkdir(parents=True)
        try:
            source_path = temp_path / 'producto.jpg'
            logo_path = temp_path / 'logo.webp'
            output_path = temp_path / 'producto-marco.webp'

            Image.new('RGB', (420, 300), (40, 150, 220)).save(source_path)
            Image.new('RGBA', (90, 90), (255, 255, 255, 0)).save(logo_path)

            result = generate_yellow_child_frame(
                source_path,
                logo_path,
                output_path,
                'Producto infantil',
            )

            self.assertEqual(result, output_path)
            self.assertTrue(output_path.exists())
            with Image.open(output_path) as generated:
                self.assertEqual(generated.size, (1080, 1350))
                self.assertEqual(generated.format, 'WEBP')
        finally:
            shutil.rmtree(temp_path, ignore_errors=True)


class WhatsappUrlTests(TestCase):
    @override_settings(BUSINESS_WHATSAPP_NUMBER='570000000000')
    def test_build_whatsapp_url_usa_numero_configurado_y_codifica_mensaje(self):
        url = build_whatsapp_url('Hola, quiero asesorÃƒÂ­a para una ocasiÃƒÂ³n especial.')
        parsed = urlparse(url)

        self.assertEqual(parsed.netloc, 'wa.me')
        self.assertEqual(parsed.path, '/570000000000')
        self.assertEqual(
            parse_qs(parsed.query)['text'][0],
            'Hola, quiero asesorÃƒÂ­a para una ocasiÃƒÂ³n especial.',
        )


class CatalogoAdminTests(TestCase):
    def setUp(self):
        self.site = AdminSite()
        self.admin_user = get_user_model().objects.create_superuser(
            username="admin-catalogo",
            email="admin@example.com",
            password="AdminSegura123!",
        )
        self.categoria = Categoria.objects.create(nombre='Regalos')
        self.producto = Producto.objects.create(
            nombre='Caja sorpresa',
            descripcion='Detalle personalizado',
            precio='45000.00',
            stock=8,
            categoria=self.categoria,
            destacado=True,
            imagen='productos/caja-sorpresa.jpeg',
        )

    def test_panel_de_productos_y_videos_carga_sin_error(self):
        self.client.force_login(self.admin_user)
        video = VideoElaboracion.objects.create(
            titulo="Proceso publicado",
            video="procesos/videos/proceso.mp4",
        )
        urls = (
            reverse("admin:productos_producto_changelist"),
            reverse("admin:productos_producto_add"),
            reverse("admin:productos_producto_change", args=[self.producto.pk]),
            reverse("admin:productos_videoelaboracion_changelist"),
            reverse("admin:productos_videoelaboracion_add"),
            reverse("admin:productos_videoelaboracion_change", args=[video.pk]),
        )

        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url, secure=True)
                self.assertEqual(response.status_code, 200)

    def test_admin_usa_nuevo_favicon(self):
        self.client.force_login(self.admin_user)

        response = self.client.get(reverse("admin:index"), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "brand-casita-favicon-32.png")
        self.assertContains(response, "brand-casita-apple-touch-icon.png")
        self.assertNotContains(response, "brand-casita-favicon.svg")

    def test_admin_principal_muestra_panel_operativo(self):
        self.client.force_login(self.admin_user)

        response = self.client.get(reverse("admin:index"), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Todo lo importante, en un solo lugar")
        self.assertContains(response, "¿Qué necesitas hacer?")
        self.assertContains(response, "Catálogo y contenido")
        self.assertContains(response, "casita_admin.js")

    def test_listado_de_productos_limita_la_carga_y_usa_imagen_diferida(self):
        Producto.objects.bulk_create(
            [
                Producto(
                    nombre=f"Referencia admin {indice}",
                    descripcion="Producto para validar paginación.",
                    precio="25000.00",
                    stock=5,
                    categoria=self.categoria,
                )
                for indice in range(24)
            ]
        )
        self.client.force_login(self.admin_user)

        response = self.client.get(reverse("admin:productos_producto_changelist"), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["cl"].result_list), 20)
        self.assertContains(response, 'loading="lazy"')
        self.assertContains(response, "Gestiona productos sin perder contexto")

    def test_formulario_de_producto_rechaza_precio_no_valido(self):
        form = ProductoAdminForm(
            data={
                "nombre": "Producto sin precio",
                "descripcion": "Prueba",
                "precio": "0",
                "stock": "2",
                "categoria": self.categoria.pk,
                "destacado": False,
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("El precio debe ser mayor que cero.", form.errors["precio"])

    def test_producto_admin_exporta_productos_a_csv(self):
        producto_admin = ProductoAdmin(Producto, self.site)

        response = producto_admin.exportar_productos_csv(
            None,
            Producto.objects.filter(pk=self.producto.pk),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        content = response.content.decode('utf-8')
        self.assertIn('Caja sorpresa', content)
        self.assertIn('Regalos', content)
        self.assertIn('Estado', content)
        self.assertIn('Imagen principal', content)
        self.assertIn('Imagenes galeria', content)
        self.assertIn('disponible', content)

    def test_categoria_admin_muestra_resumen_operativo(self):
        Producto.objects.create(
            nombre='Detalle agotado',
            descripcion='Sin stock',
            precio='22000.00',
            stock=0,
            categoria=self.categoria,
        )
        categoria_admin = CategoriaAdmin(Categoria, self.site)

        categoria = categoria_admin.get_queryset(None).get(pk=self.categoria.pk)

        self.assertIn('casita-admin-count', str(categoria_admin.total_productos(categoria)))
        self.assertIn('is-success', str(categoria_admin.productos_disponibles(categoria)))
        self.assertIn('is-danger', str(categoria_admin.productos_agotados(categoria)))

    def test_producto_admin_muestra_estado_y_galeria_con_badges(self):
        ProductoImagen.objects.create(
            producto=self.producto,
            imagen='productos/galeria/caja-extra.jpeg',
            titulo='Detalle lateral',
        )
        producto_admin = ProductoAdmin(Producto, self.site)

        producto = producto_admin.get_queryset(None).get(pk=self.producto.pk)

        self.assertIn('casita-admin-badge is-success', str(producto_admin.estado_publico(producto)))
        self.assertIn('Principal + 1', str(producto_admin.galeria_estado(producto)))

    def test_admin_incluye_enlaces_publicos_de_catalogo(self):
        producto_admin = ProductoAdmin(Producto, self.site)
        categoria_admin = CategoriaAdmin(Categoria, self.site)

        self.assertIn(
            reverse('detalle_producto', args=[self.producto.pk]),
            str(producto_admin.ver_en_tienda(self.producto)),
        )
        self.assertIn(
            f"{reverse('catalogo')}?categoria={self.categoria.pk}#catalogo",
            str(categoria_admin.ver_catalogo(self.categoria)),
        )

    def test_admin_filtra_productos_sin_imagen(self):
        producto_sin_imagen = Producto.objects.create(
            nombre='Detalle sin foto',
            descripcion='Pendiente de imagen',
            precio='25000.00',
            stock=4,
            categoria=self.categoria,
        )
        producto_admin = ProductoAdmin(Producto, self.site)
        filtro = ImagenProductoFilter(
            None,
            {'imagen_estado': 'sin_imagen'},
            Producto,
            producto_admin,
        )
        filtro.value = mock.Mock(return_value='sin_imagen')

        resultados = filtro.queryset(None, Producto.objects.all())

        self.assertIn(producto_sin_imagen, resultados)
        self.assertNotIn(self.producto, resultados)

    def test_admin_filtra_productos_sin_galeria(self):
        ProductoImagen.objects.create(
            producto=self.producto,
            imagen='productos/galeria/caja-extra.jpeg',
            titulo='Detalle lateral',
        )
        producto_sin_galeria = Producto.objects.create(
            nombre='Detalle sin galeria',
            descripcion='Producto con imagen principal solamente',
            precio='28000.00',
            stock=5,
            categoria=self.categoria,
            imagen='productos/detalle-sin-galeria.jpeg',
        )
        producto_admin = ProductoAdmin(Producto, self.site)
        filtro = GaleriaProductoFilter(
            None,
            {'galeria_estado': 'sin_galeria'},
            Producto,
            producto_admin,
        )
        filtro.value = mock.Mock(return_value='sin_galeria')

        resultados = filtro.queryset(None, Producto.objects.all())

        self.assertIn(producto_sin_galeria, resultados)
        self.assertNotIn(self.producto, resultados)

    def test_video_admin_acciones_masivas(self):
        video = VideoElaboracion.objects.create(
            titulo='Armado de prueba',
            descripcion='Proceso',
            video='procesos/videos/prueba.mp4',
            activo=False,
            destacado=False,
        )
        video_admin = VideoElaboracionAdmin(VideoElaboracion, self.site)
        video_admin.message_user = mock.Mock()

        video_admin.activar_videos(None, VideoElaboracion.objects.filter(pk=video.pk))
        video_admin.marcar_destacados(None, VideoElaboracion.objects.filter(pk=video.pk))

        video.refresh_from_db()
        self.assertTrue(video.activo)
        self.assertTrue(video.destacado)
        self.assertIn('Activo', str(video_admin.estado_publicacion(video)))
        self.assertIn('MP4', str(video_admin.archivo_video(video)))

    def test_video_admin_distingue_archivo_disponible_y_faltante(self):
        video = VideoElaboracion.objects.create(
            titulo='Proceso verificable',
            video='procesos/videos/verificable.mp4',
        )
        video_admin = VideoElaboracionAdmin(VideoElaboracion, self.site)

        with mock.patch.object(video.video.storage, 'exists', return_value=True):
            self.assertIn('MP4 listo', str(video_admin.archivo_video(video)))
            self.assertIn('<video', str(video_admin.preview_video(video)))

        with mock.patch.object(video.video.storage, 'exists', return_value=False):
            self.assertIn('MP4 faltante', str(video_admin.archivo_video(video)))
            self.assertIn('Video no disponible', str(video_admin.preview_video(video)))

    def test_video_usa_portada_generada_cuando_no_hay_portada_manual(self):
        media_root = Path('.tmp-test-media') / 'video-poster'
        poster_path = media_root / 'procesos' / 'portadas' / 'proceso.webp'
        poster_path.parent.mkdir(parents=True, exist_ok=True)
        poster_path.write_bytes(b'poster-webp')

        try:
            with override_settings(MEDIA_ROOT=media_root, MEDIA_URL='/media/'):
                video = VideoElaboracion(
                    titulo='Proceso con portada optimizada',
                    video='procesos/videos/proceso.mp4',
                )

                self.assertEqual(
                    video.display_poster_url,
                    '/media/procesos/portadas/proceso.webp',
                )
        finally:
            shutil.rmtree(media_root, ignore_errors=True)


class CatalogoViewsTests(TestCase):
    @staticmethod
    def _gif_file(nombre):
        return SimpleUploadedFile(
            nombre,
            (
                b'GIF89a\x01\x00\x01\x00\x80\x00\x00'
                b'\x00\x00\x00\xff\xff\xff!\xf9\x04\x01'
                b'\x00\x00\x00\x00,\x00\x00\x00\x00\x01'
                b'\x00\x01\x00\x00\x02\x02D\x01\x00;'
            ),
            content_type='image/gif',
        )

    def setUp(self):
        self.categoria_regalos = Categoria.objects.create(nombre='Regalos')
        self.categoria_flores = Categoria.objects.create(nombre='Flores')

        self.producto_principal = Producto.objects.create(
            nombre='Caja sorpresa',
            descripcion='Caja con dulces y detalles personalizados.',
            precio='24.99',
            stock=5,
            categoria=self.categoria_regalos,
            destacado=True,
            imagen=self._gif_file('principal.gif'),
        )
        self.producto_agotado = Producto.objects.create(
            nombre='Ramo premium',
            descripcion='Arreglo floral para ocasiones especiales.',
            precio='39.50',
            stock=0,
            categoria=self.categoria_flores,
        )
        self.relacionado = Producto.objects.create(
            nombre='Kit cumpleaÃƒÂ±ero',
            descripcion='Incluye globo, taza y tarjeta.',
            precio='18.00',
            stock=4,
            categoria=self.categoria_regalos,
        )
        self.producto_elaborado = Producto.objects.create(
            nombre='Caja grande con flores',
            descripcion='Caja con rosas, flores, globos y chocolates para una sorpresa elaborada.',
            precio='130000.00',
            stock=4,
            categoria=self.categoria_flores,
        )
        self.producto_hombre = Producto.objects.create(
            nombre='Detalle para hombre',
            descripcion='Detalle sobrio para hombres con snacks y bebida.',
            precio='90000.00',
            stock=4,
            categoria=self.categoria_regalos,
        )

        for indice in range(10):
            Producto.objects.create(
                nombre=f'Referencia extra {indice}',
                descripcion='Producto extra para paginaciÃƒÂ³n.',
                precio='10.00',
                stock=2,
                categoria=self.categoria_regalos,
            )

    def test_catalogo_muestra_busqueda_por_texto(self):
        response = self.client.get(reverse('catalogo'), {'q': 'sorpresa'}, secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Caja sorpresa')
        self.assertNotContains(response, 'Ramo premium')

    def test_desktop_design_is_default_without_preview_controls(self):
        for params in ({}, {'vista': 'invalid'}, {'vista': '<script>'}):
            response = self.client.get(reverse('inicio'), params, secure=True, follow=True)
            self.assertContains(response, 'desktop-atelier.css')
            self.assertNotContains(response, 'desktop-atelier.js')
            self.assertNotContains(response, 'desktop-preview-intro')
            self.assertContains(response, 'class="desktop-store-intro" hidden')
            self.assertNotContains(response, '?vista=atelier')

    def test_desktop_design_keeps_original_home_for_mobile(self):
        response = self.client.get(reverse('inicio'), secure=True)
        self.assertContains(response, 'desktop-atelier.css')
        self.assertContains(response, 'media="(min-width: 768px)"')
        self.assertContains(response, 'class="desktop-store-intro" hidden')
        self.assertContains(response, 'home-hero')
        self.assertContains(response, 'mobile-boutique.css')

    def test_inicio_comparte_frase_entre_movil_y_pc(self):
        response = self.client.get(reverse('inicio'), secure=True)

        self.assertTemplateUsed(response, 'partials/home_sentiment.html')
        self.assertContains(response, 'Regalos con amor para momentos', count=2)
        self.assertContains(response, 'que se quedan en el coraz&oacute;n.', count=2)
        self.assertContains(response, 'class="atelier-intro-sentiment"')
        self.assertNotContains(response, 'Detalles que se sienten.')

    def test_inicio_no_carga_imagenes_de_la_portada_decorativa(self):
        response = self.client.get(reverse('inicio'), secure=True)

        self.assertNotContains(response, 'class="mobile-cover-media"')
        self.assertNotContains(response, 'class="mobile-cover-brand"')
        self.assertContains(response, reverse('disena_regalo'))
        self.assertContains(response, reverse('catalogo') + '#catalogo')
        self.assertContains(response, 'id="mas-pedidos"')

    def test_desktop_design_preserves_catalog_filters_and_products(self):
        params = {'q': 'sorpresa', 'categoria': self.categoria_regalos.pk}
        original = self.client.get(reverse('catalogo'), params, secure=True)
        preview = self.client.get(reverse('catalogo'), {**params, 'vista': 'atelier'}, secure=True)
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(
            [p.pk for p in original.context['productos']],
            [p.pk for p in preview.context['productos']],
        )
        self.assertContains(preview, reverse('agregar_carrito', args=[self.producto_principal.pk]))
        self.assertContains(preview, 'desktop-atelier.css')
        self.assertNotContains(preview, 'desktop-atelier.js')

    def test_desktop_design_keeps_legacy_home_filter_redirect(self):
        response = self.client.get(reverse('inicio'), {'vista': 'atelier', 'q': 'sorpresa'}, secure=True)
        self.assertRedirects(response, reverse('catalogo') + '?q=sorpresa#catalogo')

    def test_old_desktop_preview_bookmark_redirects_to_home(self):
        response = self.client.get(reverse('inicio'), {'vista': 'atelier'}, secure=True)
        self.assertRedirects(response, reverse('inicio'))

    def test_home_keeps_campaign_parameters_without_opening_catalog(self):
        response = self.client.get(reverse('inicio'), {'utm_source': 'instagram'}, secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Casita de Regalos')

    def test_old_preview_flag_is_removed_without_losing_campaign(self):
        response = self.client.get(
            reverse('inicio'),
            {'vista': 'atelier', 'utm_source': 'instagram'},
            secure=True,
        )

        self.assertRedirects(response, reverse('inicio') + '?utm_source=instagram')

    def test_migracion_agrega_nuevos_desayunos_en_su_categoria(self):
        categoria = Categoria.objects.get(nombre='Cumpleaños y desayunos')
        super_desayuno = Producto.objects.get(imagen='productos/desayunos/super-desayuno-20260812.jpeg')
        desayuno_corazon = Producto.objects.get(imagen='productos/desayunos/desayuno-corazon-20260812.jpeg')

        self.assertEqual(super_desayuno.nombre, 'Super desayuno')
        self.assertEqual(desayuno_corazon.nombre, 'Desayuno corazón')
        self.assertEqual(str(super_desayuno.precio), '125000.00')
        self.assertEqual(str(desayuno_corazon.precio), '124000.00')
        self.assertEqual(super_desayuno.categoria_id, categoria.id)
        self.assertEqual(desayuno_corazon.categoria_id, categoria.id)

    def test_inicio_muestra_bloques_de_servicio(self):
        response = self.client.get(reverse('inicio'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Bello, Antioquia')
        self.assertContains(response, 'C&oacute;mo comprar')
        self.assertContains(response, 'Medios de pago')
        self.assertContains(response, 'Regalos m&aacute;s pedidos')
        self.assertContains(response, 'Ideas principales para elegir r&aacute;pido')
        self.assertContains(response, 'brand-casita-favicon-32.png')
        self.assertContains(response, 'brand-casita-apple-touch-icon.png')
        self.assertContains(response, 'productos/site.webmanifest')
        self.assertNotContains(response, 'brand-casita-favicon.svg')
        self.assertContains(response, 'Ver cat&aacute;logo completo')
        self.assertContains(response, 'Armar regalo a medida')
        self.assertContains(response, 'Ver sugeridos')
        self.assertContains(response, 'Arma tu regalo a medida en una vista dedicada')
        self.assertContains(response, reverse('disena_regalo'))
        self.assertContains(response, 'floating-designer')
        self.assertContains(response, 'aria-label="Armar regalo a medida"')
        self.assertNotContains(response, 'Beta sin API')
        self.assertNotContains(response, 'data-gift-designer')
        self.assertContains(response, 'acabados especiales')
        self.assertContains(response, 'base real del cat')
        self.assertContains(response, 'hero-process-panel')
        self.assertContains(response, 'Crear mi regalo')
        self.assertContains(response, 'Explorar ideas')
        self.assertContains(response, 'featured-catalog')
        self.assertNotContains(response, 'data-track-click')
        self.assertNotContains(response, 'registrar_interaccion')
        self.assertNotContains(response, 'Premium floral')

    def test_inicio_muestra_cuatro_favoritos_con_enlace_en_la_imagen(self):
        response = self.client.get(reverse('inicio'), secure=True)

        self.assertEqual(len(response.context['productos_destacados_home']), 4)
        self.assertContains(response, 'class="product-image-link"', count=4)
        for producto in response.context['productos_destacados_home']:
            self.assertContains(
                response,
                f'class="product-image-link" href="{reverse("detalle_producto", args=[producto.pk])}"',
            )

    def test_navegacion_destaca_la_pagina_actual(self):
        for url_name, label in (
            ('inicio', 'Inicio'),
            ('catalogo', 'Cat&aacute;logo'),
            ('como_comprar', 'C&oacute;mo comprar'),
        ):
            with self.subTest(page=url_name):
                response = self.client.get(reverse(url_name), secure=True)
                self.assertContains(response, f'class="header-link" aria-current="page">{label}</a>')

    def test_inicio_no_reintroduce_destacados_agotados(self):
        agotado_destacado = Producto.objects.create(
            nombre='Destacado agotado',
            descripcion='No debe aparecer en la portada.',
            precio='50000.00',
            stock=0,
            categoria=self.categoria_regalos,
            destacado=True,
        )

        response = self.client.get(reverse('inicio'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(agotado_destacado, response.context['destacados'])
        self.assertTrue(all(producto.stock > 0 for producto in response.context['destacados']))

    def test_paginas_publicas_no_exponen_datos_bancarios(self):
        for url_name in ('inicio', 'como_comprar'):
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name), secure=True)

                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, '58066610009')
                self.assertNotContains(response, 'Cuenta de ahorros')
                self.assertNotContains(response, 'a nombre de M')
                self.assertContains(response, 'datos oficiales')
                self.assertContains(response, 'Opciones de pago seguras')
                self.assertContains(response, 'class="payment-logo"', count=2)
                self.assertNotContains(response, 'Confirmaci&oacute;n segura')

    def test_disena_regalo_muestra_configurador_completo(self):
        response = self.client.get(reverse('disena_regalo'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Arma tu regalo a medida')
        self.assertContains(response, 'data-gift-designer')
        self.assertContains(response, 'Acabados especiales')
        self.assertContains(response, 'Empezar a crear mi regalo')
        self.assertContains(response, 'Enviar idea por WhatsApp')
        self.assertContains(response, 'Elige el modelo inicial')
        self.assertContains(response, 'No eliges el regalo final aqu&iacute;')
        self.assertContains(response, 'Sugerido para tu idea')
        self.assertContains(response, 'M&aacute;s sencillo')
        self.assertContains(response, 'M&aacute;s completo')
        self.assertContains(response, 'Modelo inicial')
        self.assertContains(response, 'Ver m&aacute;s modelos')
        self.assertContains(response, 'Ver modelos parecidos')
        self.assertContains(response, 'designer-gift-cta')
        self.assertNotContains(response, 'Base recomendada')
        self.assertNotContains(response, 'Elige una base para personalizar')
        self.assertNotContains(response, 'M&aacute;s econ&oacute;mica')
        self.assertNotContains(response, 'Base de partida')
        self.assertNotContains(response, 'Beta sin API')

    @override_settings(BUSINESS_WHATSAPP_NUMBER='570000000000')
    def test_inicio_usa_numero_whatsapp_configurado(self):
        response = self.client.get(reverse('inicio'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'https://wa.me/570000000000')

    def test_inicio_muestra_videos_de_elaboracion_activos(self):
        VideoElaboracion.objects.create(
            titulo='Armado de detalle personalizado',
            descripcion='Proceso real de decoraciÃƒÂ³n y empaque.',
            video='procesos/videos/proceso.mp4',
            portada='procesos/portadas/proceso.webp',
            destacado=True,
        )
        VideoElaboracion.objects.create(
            titulo='Video oculto',
            descripcion='No debe aparecer si esta inactivo.',
            video='procesos/videos/oculto.mp4',
            activo=False,
        )

        response = self.client.get(reverse('inicio'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'process-video-card')
        self.assertContains(response, 'Armado de detalle personalizado')
        self.assertContains(response, '<video muted loop preload="none" playsinline')
        self.assertNotContains(response, '<video autoplay')
        self.assertContains(response, 'id="hero-process-video"')
        self.assertContains(response, 'autoplay')
        self.assertNotContains(response, 'data-hero-video-sound')
        self.assertContains(response, 'Mira c&oacute;mo preparamos tu regalo')
        self.assertContains(response, 'Preparado especialmente para tu ocasi&oacute;n')
        self.assertNotContains(response, 'Hecho a mano')
        self.assertNotContains(response, 'Detr&aacute;s de cada regalo')
        self.assertContains(response, 'data-src="/media/procesos/videos/proceso.mp4"')
        self.assertContains(response, 'src="/media/procesos/videos/proceso.mp4"')
        self.assertContains(response, 'poster="/media/procesos/portadas/proceso.webp"')
        self.assertContains(response, 'data-video-load-state="idle"')
        self.assertNotContains(response, 'data-video-play')
        self.assertNotContains(response, 'data-video-play-label')
        self.assertContains(response, 'storefront-core.js')
        core_js = Path(finders.find('productos/js/storefront-core.js')).read_text(encoding='utf-8')
        self.assertIn('backgroundVideoHydrated', core_js)
        self.assertContains(response, 'type="video/mp4"')
        self.assertNotContains(response, 'Video oculto')

    def test_inicio_envia_headers_de_seguridad(self):
        response = self.client.get(reverse('inicio'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn('Content-Security-Policy', response.headers)
        self.assertEqual(response.headers['X-Frame-Options'], 'DENY')
        self.assertIn('Permissions-Policy', response.headers)

    def test_paginas_legales_cargan_correctamente(self):
        como_comprar = self.client.get(reverse('como_comprar'), secure=True)
        terminos = self.client.get(reverse('terminos_condiciones'), secure=True)
        privacidad = self.client.get(reverse('aviso_privacidad'), secure=True)
        preguntas = self.client.get(reverse('preguntas_frecuentes'), secure=True)

        self.assertContains(como_comprar, 'C&oacute;mo comprar')
        self.assertContains(como_comprar, 'HowTo')
        self.assertEqual(terminos.status_code, 200)
        self.assertContains(terminos, 'T&eacute;rminos y condiciones')
        self.assertEqual(privacidad.status_code, 200)
        self.assertContains(privacidad, 'Aviso de privacidad')
        self.assertEqual(preguntas.status_code, 200)
        self.assertContains(preguntas, 'Preguntas frecuentes')
        self.assertContains(preguntas, 'FAQPage')

    def test_sitemap_y_robots_exponen_urls_publicas(self):
        robots = self.client.get(reverse('robots_txt'), secure=True)
        sitemap = self.client.get(reverse('sitemap_xml'), secure=True)

        self.assertEqual(robots.status_code, 200)
        self.assertContains(robots, 'Sitemap:')
        self.assertContains(robots, '/sitemap.xml')
        self.assertContains(robots, 'Disallow: /admin/')

        self.assertEqual(sitemap.status_code, 200)
        self.assertContains(sitemap, '<urlset')
        self.assertContains(sitemap, reverse('inicio'))
        self.assertContains(sitemap, reverse('catalogo'))
        self.assertContains(sitemap, reverse('disena_regalo'))
        self.assertContains(sitemap, reverse('como_comprar'))
        self.assertContains(sitemap, reverse('preguntas_frecuentes'))
        self.assertContains(sitemap, reverse('detalle_producto', args=[self.producto_principal.id]))

    def test_catalogo_filtra_por_categoria(self):
        response = self.client.get(reverse('catalogo'), {'categoria': self.categoria_flores.id}, secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Ramo premium')
        self.assertNotContains(response, 'Caja sorpresa')
        self.assertNotContains(response, 'id="disena-tu-regalo" data-gift-designer')

    def test_catalogo_filtra_por_presupuesto_atributo_y_persona(self):
        response = self.client.get(
            reverse('catalogo'),
            {'presupuesto': '120_170', 'atributos': ['flores']},
            secure=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Caja grande con flores')
        self.assertNotContains(
            response,
            f'<a href="{reverse("detalle_producto", args=[self.producto_principal.id])}" class="product-title-link">{self.producto_principal.nombre}</a>',
            html=True,
        )
        self.assertContains(response, '$120.000 - $170.000')
        self.assertContains(response, 'Con flores')

        response = self.client.get(reverse('catalogo'), {'persona': 'el'}, secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Detalle para hombre')
        self.assertNotContains(
            response,
            f'<a href="{reverse("detalle_producto", args=[self.producto_agotado.id])}" class="product-title-link">{self.producto_agotado.nombre}</a>',
            html=True,
        )

    def test_catalogo_interpreta_busqueda_por_presupuesto(self):
        response = self.client.get(reverse('catalogo'), {'q': 'menos de 100 mil'}, secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Caja sorpresa')
        self.assertNotContains(
            response,
            f'<a href="{reverse("detalle_producto", args=[self.producto_elaborado.id])}" class="product-title-link">{self.producto_elaborado.nombre}</a>',
            html=True,
        )

    def test_detalle_producto_muestra_relacionados(self):
        response = self.client.get(reverse('detalle_producto', args=[self.producto_principal.id]), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Caja sorpresa')
        self.assertContains(response, 'Kit cumpleaÃƒÂ±ero')
        self.assertContains(response, 'Siguiente')
        self.assertContains(response, reverse('detalle_producto', args=[self.relacionado.id]))
        self.assertContains(response, 'Tiempo recomendado')
        self.assertContains(response, 'Ideal para')
        self.assertContains(response, 'Puede variar')
        self.assertContains(response, 'Detalles del pedido')
        self.assertContains(response, 'page-producto_detalle-1.css')
        detail_css = Path(finders.find('productos/css/page-producto_detalle-1.css')).read_text(encoding='utf-8')
        self.assertIn('.detail-selling-points', detail_css)
        self.assertIn('display: grid !important;', detail_css)
        self.assertIn('grid-template-columns: 1fr !important;', detail_css)
        self.assertContains(response, 'Agregar a mi cotizaci&oacute;n')
        self.assertContains(response, 'Cotizar por WhatsApp')
        self.assertContains(response, 'class="product-detail-page"')
        self.assertContains(response, 'class="detail-mobile-showcase"')
        self.assertContains(response, 'class="detail-mobile-bar"')
        self.assertContains(response, '<meta property="og:type" content="product">', html=True)
        self.assertContains(response, '"@type": "Product"')
        self.assertContains(response, '"priceCurrency": "COP"')
        siguiente_esperado = (
            Producto.objects.filter(categoria=self.categoria_regalos)
            .exclude(pk=self.producto_principal.pk)
            .order_by('-destacado', 'nombre', 'id')
            .values_list('id', flat=True)
            .first()
        )
        self.assertEqual(response.context['producto_siguiente_id'], siguiente_esperado)

    def test_detalle_producto_muestra_galeria_cuando_hay_varias_imagenes(self):
        ProductoImagen.objects.create(
            producto=self.producto_principal,
            imagen=self._gif_file('extra.gif'),
            titulo='Vista lateral',
            orden=1,
        )

        response = self.client.get(reverse('detalle_producto', args=[self.producto_principal.id]), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-gallery-thumb')
        self.assertContains(response, 'data-gallery-prev')
        self.assertContains(response, 'Vista lateral')

    def test_catalogo_marca_productos_agotados(self):
        response = self.client.get(reverse('catalogo'), {'q': 'ramo'}, secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Ramo premium')
        self.assertContains(response, 'Agotado')

    def test_catalogo_no_muestra_cantidades_de_stock(self):
        response = self.client.get(reverse('catalogo'), {'q': 'sorpresa'}, secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Disponible')
        self.assertNotContains(response, '5 unidades')
        self.assertNotContains(response, 'Ultimas')

    def test_detalle_no_muestra_cantidad_de_stock(self):
        response = self.client.get(reverse('detalle_producto', args=[self.producto_principal.id]), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Disponible para pedido')
        self.assertNotContains(response, '5 unidades')

    def test_catalogo_permite_abrir_detalle_desde_el_nombre(self):
        response = self.client.get(reverse('catalogo'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            f'<a href="{reverse("detalle_producto", args=[self.producto_principal.id])}" class="product-title-link">{self.producto_principal.nombre}</a>',
            html=True,
        )
        self.assertContains(
            response,
            f'<a href="{reverse("detalle_producto", args=[self.producto_principal.id])}" class="btn-outline product-detail-action">Ver detalle</a>',
            html=True,
        )
        self.assertContains(response, 'page-partials-storefront_styles-1.css')
        catalog_css = Path(finders.find('productos/css/page-base-1.css')).read_text(encoding='utf-8')
        self.assertIn('.catalog-layout .product-actions .product-detail-action', catalog_css)
        self.assertIn('.catalog-layout .product-actions', catalog_css)
        self.assertIn('display: inline-flex !important;', catalog_css)
        self.assertNotContains(response, 'class="product-detail-inline"')
        self.assertNotIn(
            '.catalog-page .product-actions .btn-outline {\n            display: none;',
            response.content.decode(),
        )

    def test_catalogo_mantiene_anchor_en_paginacion_y_filtros(self):
        response = self.client.get(reverse('catalogo'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '?page=2#catalogo')
        self.assertContains(
            response,
            f'{reverse("catalogo")}?categoria={self.categoria_regalos.id}#catalogo',
        )
        self.assertContains(response, 'class="catalog-chip js-catalog-nav is-active"')

    def test_barra_superior_marca_categoria_actual(self):
        response = self.client.get(reverse('catalogo'), {'categoria': self.categoria_flores.id}, secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            f'href="{reverse("catalogo")}?categoria={self.categoria_flores.id}#catalogo" class="category-pill is-active" aria-current="page"',
        )
        self.assertNotContains(response, 'href="/#catalogo" class="category-pill is-active"')

    def test_inicio_integra_mascota_cora_en_el_asistente(self):
        response = self.client.get(reverse('inicio'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="assistant-title">Cora</strong>')
        self.assertContains(response, 'Abrir asistente Cora')
        self.assertContains(response, static('productos/img/assistant-cora.webp'), count=3)
        self.assertContains(response, 'page-base-1.css')
        base_css = Path(finders.find('productos/css/page-base-1.css')).read_text(encoding='utf-8')
        self.assertIn('@keyframes coraIdle', base_css)
        self.assertContains(response, 'storefront-core.js')
        core_js = Path(finders.find('productos/js/storefront-core.js')).read_text(encoding='utf-8')
        self.assertIn("playAssistantGesture('greeting', 820)", core_js)
        self.assertIn("playAssistantGesture('celebrating', 760)", core_js)
        self.assertIsNotNone(finders.find('productos/img/assistant-cora.webp'))

    def test_asistente_devuelve_fallback_si_no_hay_api_key(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            response = self.client.post(
                reverse('assistant_chat'),
                data=json.dumps(
                    {
                        "message": "Quiero algo tematico para una nina",
                        "history": [],
                    }
                ),
                content_type='application/json',
                secure=True,
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["mode"], "fallback")
        self.assertIn("te recomiendo empezar", payload["reply"].lower())
        self.assertTrue(payload["actions"])

    def test_asistente_no_sugiere_producto_sin_contexto_suficiente(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            response = self.client.post(
                reverse('assistant_chat'),
                data=json.dumps({"message": "AyÃºdame a elegir un regalo", "history": []}),
                content_type='application/json',
                secure=True,
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("tres datos", payload["reply"].lower())
        self.assertEqual(
            [action["label"] for action in payload["actions"]],
            ["Ver catálogo", "WhatsApp"],
        )

    def test_asistente_explica_lista_para_cotizar(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            response = self.client.post(
                reverse('assistant_chat'),
                data=json.dumps(
                    {
                        "message": "CÃ³mo funciona la lista para cotizar",
                        "history": [],
                    }
                ),
                content_type='application/json',
                secure=True,
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertIn("lista para cotizar", payload["reply"].lower())
        self.assertIn("sin pagar", payload["reply"].lower())
        self.assertIn("Ver mi lista", [action["label"] for action in payload["actions"]])

    def test_asistente_explica_regalo_a_medida(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            response = self.client.post(
                reverse('assistant_chat'),
                data=json.dumps(
                    {
                        "message": "Quiero armar un regalo a medida",
                        "history": [],
                    }
                ),
                content_type='application/json',
                secure=True,
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertIn("referencia inicial", payload["reply"].lower())
        self.assertIn("Armar regalo", [action["label"] for action in payload["actions"]])

    def test_asistente_conserva_ocasion_del_historial_para_recomendar(self):
        categoria = Categoria.objects.create(nombre='Amor y aniversario asistente')
        producto = Producto.objects.create(
            nombre='Detalle romÃ¡ntico contexto',
            descripcion='Regalo pensado para pareja y aniversario.',
            precio='78000.00',
            stock=3,
            categoria=categoria,
            destacado=True,
        )

        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            response = self.client.post(
                reverse('assistant_chat'),
                data=json.dumps(
                    {
                        "message": "Tengo 80 mil",
                        "history": [{"role": "user", "text": "Me gustÃ³ Amor y aniversario asistente"}],
                    }
                ),
                content_type='application/json',
                secure=True,
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn(producto.nombre.lower(), payload["reply"].lower())
        self.assertTrue(any(action["label"].startswith('Ver ') for action in payload["actions"]))

    def test_asistente_describe_contenido_real_de_la_lista(self):
        session = self.client.session
        session['carrito'] = {str(self.producto_principal.id): 2}
        session.save()

        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            response = self.client.post(
                reverse('assistant_chat'),
                data=json.dumps(
                    {
                        "message": "QuÃ© tengo en mi lista para cotizar",
                        "history": [],
                    }
                ),
                content_type='application/json',
                secure=True,
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn(self.producto_principal.nombre.lower(), payload["reply"].lower())
        self.assertIn('2 unidades', payload["reply"].lower())
        self.assertIn('Ver mi lista', [action["label"] for action in payload["actions"]])

    def test_asistente_rechaza_mensajes_excesivamente_largos(self):
        response = self.client.post(
            reverse('assistant_chat'),
            data=json.dumps({"message": "a" * 501, "history": []}),
            content_type='application/json',
            secure=True,
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])

    def test_contexto_del_asistente_se_construye_con_una_consulta(self):
        cache.delete("assistant.catalog.context")

        with self.assertNumQueries(1):
            context = _serialize_catalog_context()

        self.assertIn(self.producto_principal.nombre, context)
        cache.delete("assistant.catalog.context")

    def test_asistente_rechaza_payload_que_no_es_un_objeto(self):
        response = self.client.post(
            reverse('assistant_chat'),
            data=json.dumps([]),
            content_type='application/json',
            secure=True,
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])

    def test_asistente_puede_responder_en_modo_ai(self):
        with mock.patch(
            "productos.assistant_views.get_assistant_reply",
            return_value={
                "message": "Te recomiendo revisar tematicos e infantiles y luego confirmar por WhatsApp.",
                "mode": "ai",
                "configured": True,
                "actions": [{"label": "Ver catÃƒÂ¡logo", "href": "/catalogo/#catalogo"}],
            },
        ):
            response = self.client.post(
                reverse('assistant_chat'),
                data=json.dumps(
                    {
                        "message": "Tengo 80 mil para un detalle infantil",
                        "history": [{"role": "user", "text": "Hola"}],
                    }
                ),
                content_type='application/json',
                secure=True,
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["mode"], "ai")
        self.assertTrue(payload["configured"])
        self.assertIn("whatsapp", payload["reply"].lower())

    def test_asistente_valida_mensaje_vacio(self):
        response = self.client.post(
            reverse('assistant_chat'),
            data=json.dumps({"message": "   ", "history": []}),
            content_type='application/json',
            secure=True,
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])


class CatalogManagementCommandTests(TestCase):
    def test_import_catalog_products_dry_run_no_escribe_en_db(self):
        temp_path = Path('.tmp-test-media') / 'catalog-import' / 'productos.json'
        temp_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            temp_path.write_text(
                json.dumps(
                    [
                        {
                            'nombre': 'Detalle temporal',
                            'categoria': 'Pruebas',
                            'descripcion': 'Producto de prueba.',
                            'precio': '45000.00',
                            'stock': 7,
                            'imagen': 'productos/prueba.jpeg',
                        }
                    ]
                ),
                encoding='utf-8',
            )

            output = StringIO()
            call_command('import_catalog_products', str(temp_path), '--dry-run', stdout=output)

            self.assertIn('DRY RUN', output.getvalue())
            self.assertFalse(Producto.objects.filter(nombre='Detalle temporal').exists())
        finally:
            shutil.rmtree(temp_path.parent.parent, ignore_errors=True)

class UltraCorreccionRegressionTests(TestCase):
    def test_orden_cumpleanos_no_filtra_productos_fuera(self):
        from .selectors import get_catalog_queryset

        p1 = Producto.objects.create(nombre="Caja cumple", precio=50000, stock=5)
        p2 = Producto.objects.create(nombre="Detalle neutro", precio=45000, stock=5)
        qs, _, _ = get_catalog_queryset(order="cumpleanos")
        ids = set(qs.values_list("id", flat=True))
        self.assertIn(p1.id, ids)
        self.assertIn(p2.id, ids)

    def test_accion_masiva_admin_invalida_caches_catalogo_y_asistente(self):
        from django.contrib.admin.sites import AdminSite
        from django.contrib.messages.storage.fallback import FallbackStorage
        from django.core.cache import cache
        from django.test import RequestFactory
        from .context_processors import ASSISTANT_CATALOG_CACHE_KEY, CATEGORIES_MENU_CACHE_KEY

        product = Producto.objects.create(nombre="Caja cache", precio=60000, stock=5)
        cache.set(CATEGORIES_MENU_CACHE_KEY, ["stale"], 300)
        cache.set(ASSISTANT_CATALOG_CACHE_KEY, "stale", 300)

        admin_instance = ProductoAdmin(Producto, AdminSite())
        request = RequestFactory().post("/admin/productos/producto/")
        request.user = get_user_model().objects.create_superuser("admincache", "a@b.com", "Pass123456!")
        setattr(request, "session", "session")
        setattr(request, "_messages", FallbackStorage(request))

        admin_instance.marcar_agotado(request, Producto.objects.filter(pk=product.pk))

        self.assertIsNone(cache.get(CATEGORIES_MENU_CACHE_KEY))
        self.assertIsNone(cache.get(ASSISTANT_CATALOG_CACHE_KEY))

    def test_storefront_usa_scripts_externos_sin_inline(self):
        import re

        product = Producto.objects.create(nombre="Caja JS externo", precio=45000, stock=3)
        for url, expected_js in (
            (reverse("disena_regalo"), "designer.js"),
            (reverse("detalle_producto", args=[product.pk]), "product-gallery.js"),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                html = response.content.decode("utf-8")
                self.assertIn(expected_js, html)
                inline_scripts = re.findall(
                    r"<script(?![^>]*\bsrc=)(?![^>]*application/ld\+json)[^>]*>",
                    html,
                    flags=re.IGNORECASE,
                )
                self.assertEqual(inline_scripts, [])

    def test_openai_circuit_breaker_abre_y_sirve_fallback(self):
        from unittest import mock
        from django.core.cache import cache
        from .assistant_service import (
            ASSISTANT_CB_FAILS_KEY,
            ASSISTANT_CB_OPEN_KEY,
            AssistantProviderError,
            get_assistant_reply,
        )

        cache.clear()
        with mock.patch.dict("os.environ", {"OPENAI_API_KEY": "sk-test-key"}), mock.patch(
            "productos.assistant_service._call_openai_responses_api",
            side_effect=AssistantProviderError("down"),
        ) as mocked_call:
            for _ in range(3):
                reply = get_assistant_reply("hola")
                self.assertEqual(reply["mode"], "fallback")
            self.assertTrue(cache.get(ASSISTANT_CB_OPEN_KEY))
            # Next call must skip provider entirely while circuit is open.
            reply_open = get_assistant_reply("hola")
            self.assertEqual(reply_open["mode"], "fallback")
            self.assertEqual(mocked_call.call_count, 3)
        cache.delete(ASSISTANT_CB_FAILS_KEY)
        cache.delete(ASSISTANT_CB_OPEN_KEY)

    def test_optimize_media_images_rechaza_fuera_de_media_root(self):
        from django.core.management import call_command
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            call_command("optimize_media_images", path="productos/static")
