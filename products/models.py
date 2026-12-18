from django.db import models


class ProductInfo(models.Model):
    barcode = models.CharField(max_length=255, blank=True)
    product_name = models.CharField(max_length=255)
    image_url = models.URLField(blank=True, null=True)

    def __str__(self):
        return self.product_name or "Unnamed Product"


class ProductIngredient(models.Model):
    product = models.ForeignKey(
        ProductInfo,
        on_delete=models.CASCADE,
        related_name="ingredients"
    )
    ingredient_name = models.CharField(max_length=255)
    explanation = models.TextField()

    def __str__(self):
        return f"{self.ingredient_name}"


class ProductPro(models.Model):
    product = models.ForeignKey(
        ProductInfo,
        on_delete=models.CASCADE,
        related_name="pros"
    )
    pro = models.TextField()

    def __str__(self):
        return self.pro[:50]


class ProductCon(models.Model):
    product = models.ForeignKey(
        ProductInfo,
        on_delete=models.CASCADE,
        related_name="cons"
    )
    con = models.TextField()

    def __str__(self):
        return self.con[:50]


class ProductCalorie(models.Model):
    product = models.ForeignKey(
        ProductInfo,
        on_delete=models.CASCADE,
        related_name="calories"
    )
    component_name = models.CharField(max_length=255)
    kcal_value = models.CharField(max_length=255)

    def __str__(self):
        return f"{self.component_name}: {self.kcal_value}"
