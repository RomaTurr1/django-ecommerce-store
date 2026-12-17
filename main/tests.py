from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from .models import Category, Product, Review
from .forms import ReviewForm


class ReviewFeatureTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.category = Category.objects.create(name="gadzhety", slug="gadzhety")
        self.product1 = Product.objects.create(
            category=self.category,
            name="Смартфон X",
            slug="smartfon-x",
            price=Decimal("50000.00"),
            available=True
        )
        self.product2 = Product.objects.create(
            category=self.category,
            name="Ноутбук Pro",
            slug="noutbuk-pro",
            price=Decimal("120000.00"),
            available=True
        )

    def test_empty_reviews_message(self):
        """Если список пуст, выводится сообщение 'У этого товара пока нет отзывов'."""
        url = reverse('product_detail', kwargs={'pk': self.product1.pk, 'slug': self.product1.slug})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "У этого товара пока нет отзывов")

    def test_create_review_success_and_ordering(self):
        """Отправка отзыва: привязка к товару, редирект, отображение первым в списке и формат '4/5'."""
        url = reverse('product_detail', kwargs={'pk': self.product1.pk, 'slug': self.product1.slug})

        # Старый отзыв
        Review.objects.create(
            product=self.product1,
            author="Алексей",
            rating=5,
            text="Отличный телефон!"
        )

        # Отправляем новый отзыв
        response = self.client.post(url, data={
            'author': 'Мария',
            'rating': 4,
            'text': 'Хороший экран'
        })
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, url)

        # Проверяем страницу товара после редиректа
        follow_response = self.client.get(url)
        self.assertEqual(follow_response.status_code, 200)
        self.assertContains(follow_response, "Мария")
        self.assertContains(follow_response, "Хороший экран")
        self.assertContains(follow_response, "4/5")

        # Проверяем, что новый отзыв идет первым
        reviews = list(follow_response.context['reviews'])
        self.assertEqual(len(reviews), 2)
        self.assertEqual(reviews[0].text, "Хороший экран")
        self.assertEqual(reviews[0].author, "Мария")
        self.assertEqual(reviews[1].author, "Алексей")

    def test_reviews_isolation_between_products(self):
        """У каждого товара должны быть только его собственные отзывы."""
        Review.objects.create(
            product=self.product1,
            author="Пользователь 1",
            rating=5,
            text="Отзыв для товара 1"
        )
        Review.objects.create(
            product=self.product2,
            author="Пользователь 2",
            rating=3,
            text="Отзыв для товара 2"
        )

        url1 = reverse('product_detail', kwargs={'pk': self.product1.pk, 'slug': self.product1.slug})
        url2 = reverse('product_detail', kwargs={'pk': self.product2.pk, 'slug': self.product2.slug})

        response1 = self.client.get(url1)
        self.assertContains(response1, "Отзыв для товара 1")
        self.assertNotContains(response1, "Отзыв для товара 2")

        response2 = self.client.get(url2)
        self.assertContains(response2, "Отзыв для товара 2")
        self.assertNotContains(response2, "Отзыв для товара 1")

    def test_validation_empty_author_preserves_text(self):
        """При пустом имени форма не проходит валидацию, текст отзыва сохраняется."""
        url = reverse('product_detail', kwargs={'pk': self.product1.pk, 'slug': self.product1.slug})
        response = self.client.post(url, data={
            'author': '',
            'rating': 4,
            'text': 'Текст комментария без автора'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Текст комментария без автора')
        self.assertTrue(response.context['form'].errors)
        self.assertIn('author', response.context['form'].errors)


class CompareFeatureTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.cat_gadgets = Category.objects.create(name="gadzhety", slug="gadzhety")
        self.cat_clothes = Category.objects.create(name="clothes", slug="clothes")
        self.product_a = Product.objects.create(
            category=self.cat_gadgets,
            name="Товар А",
            slug="tovar-a",
            price=Decimal("1000.00"),
            description="Описание А",
            available=True,
        )
        self.product_b = Product.objects.create(
            category=self.cat_gadgets,
            name="Товар Б",
            slug="tovar-b",
            price=Decimal("2500.00"),
            description="Описание Б",
            available=True,
        )
        self.product_c = Product.objects.create(
            category=self.cat_clothes,
            name="Товар В",
            slug="tovar-v",
            price=Decimal("3900.00"),
            description="Описание В",
            available=True,
        )

    def test_catalog_has_compare_button_and_nav_link(self):
        response = self.client.get(reverse('main'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Сравнить')
        self.assertContains(response, reverse('compare_detail'))
        self.assertContains(response, 'Сравнение')
        self.assertContains(response, 'csrfmiddlewaretoken')

    def test_empty_compare_page(self):
        response = self.client.get(reverse('compare_detail'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Пока нечего сравнивать')
        self.assertContains(response, f'href="{reverse("main")}"')

    def test_add_one_product_and_no_duplicates(self):
        add_url = reverse('add_to_compare', kwargs={'product_id': self.product_a.id})
        resp = self.client.post(add_url)
        self.assertRedirects(resp, reverse('main'))
        self.assertEqual(self.client.session['compare'], [self.product_a.id])

        # Повторное добавление не создает копию
        self.client.post(add_url)
        self.assertEqual(self.client.session['compare'], [self.product_a.id])

        # В каталоге отображается отметка «В сравнении»
        catalog_resp = self.client.get(reverse('main'))
        self.assertContains(catalog_resp, 'В сравнении')

        # На странице сравнения один товар и ссылка «Выбрать второй товар»
        compare_resp = self.client.get(reverse('compare_detail'))
        self.assertContains(compare_resp, 'Товар А')
        self.assertContains(compare_resp, 'Выбрать второй товар')
        self.assertContains(compare_resp, 'Убрать')

    def test_three_products_scenario(self):
        # Добавляем А и Б
        self.client.post(reverse('add_to_compare', kwargs={'product_id': self.product_a.id}))
        self.client.post(reverse('add_to_compare', kwargs={'product_id': self.product_b.id}))
        self.assertEqual(self.client.session['compare'], [self.product_a.id, self.product_b.id])

        # Сверяем цены и характеристики на странице сравнения
        compare_resp = self.client.get(reverse('compare_detail'))
        self.assertContains(compare_resp, 'Товар А')
        self.assertContains(compare_resp, '1000.00 руб.')
        self.assertContains(compare_resp, 'Описание А')
        self.assertContains(compare_resp, 'Товар Б')
        self.assertContains(compare_resp, '2500.00 руб.')
        self.assertContains(compare_resp, 'Описание Б')
        self.assertContains(compare_resp, 'Гаджеты')

        # Пробуем добавить В — остаются А и Б, выводится сообщение
        resp_c = self.client.post(
            reverse('add_to_compare', kwargs={'product_id': self.product_c.id}),
            follow=True,
        )
        self.assertContains(resp_c, 'Сначала уберите один товар из сравнения')
        self.assertEqual(self.client.session['compare'], [self.product_a.id, self.product_b.id])

        compare_resp = self.client.get(reverse('compare_detail'))
        self.assertContains(compare_resp, 'Товар А')
        self.assertContains(compare_resp, 'Товар Б')
        self.assertNotContains(compare_resp, 'Товар В')

        # Убираем А, остаемся на странице сравнения
        remove_a = self.client.post(
            reverse('remove_from_compare', kwargs={'product_id': self.product_a.id})
        )
        self.assertRedirects(remove_a, reverse('compare_detail'))
        self.assertEqual(self.client.session['compare'], [self.product_b.id])

        # Добавляем В — теперь сравниваются Б и В
        self.client.post(reverse('add_to_compare', kwargs={'product_id': self.product_c.id}))
        self.assertEqual(self.client.session['compare'], [self.product_b.id, self.product_c.id])

        compare_resp = self.client.get(reverse('compare_detail'))
        self.assertContains(compare_resp, 'Товар Б')
        self.assertContains(compare_resp, 'Товар В')
        self.assertContains(compare_resp, 'Одежда')
        self.assertNotContains(compare_resp, 'Товар А')

        # Удаляем оба товара и проверяем пустой список и ссылку в каталог
        self.client.post(reverse('remove_from_compare', kwargs={'product_id': self.product_b.id}))
        final_resp = self.client.post(
            reverse('remove_from_compare', kwargs={'product_id': self.product_c.id}),
            follow=True,
        )
        self.assertEqual(self.client.session['compare'], [])
        self.assertContains(final_resp, 'Пока нечего сравнивать')
        self.assertContains(final_resp, f'href="{reverse("main")}"')
