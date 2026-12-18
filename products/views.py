from django.shortcuts import render
from products.models import (
    ProductInfo, ProductIngredient, ProductPro, ProductCon, ProductCalorie
)

# Create your views here.

def save_product_from_response(parsed):
    """
    Save product data from the parsed JSON into the database.
    """
    # Helper function to safely truncate strings
    def truncate(value, max_length):
        if value is None:
            return ""
        return str(value)[:max_length]
    
    # 1. Save ProductInfo with truncation
    barcode = truncate(parsed.get("barcode"), 255)
    product_name = truncate(parsed.get("product_name"), 255)
    image_url = truncate(parsed.get("image_url"), 200)  # URLField default max_length
    
    product, _ = ProductInfo.objects.get_or_create(
        barcode=barcode,
        defaults={
            "product_name": product_name,
            "image_url": image_url
        }
    )
    
    # 2. Save Ingredients
    ingredients = parsed.get("ingredients", [])
    for ingredient in ingredients:
        ingredient_name = truncate(ingredient.get("name"), 255)
        explanation = truncate(ingredient.get("explanation"), 1000)
        
        if ingredient_name:  # Only save if name exists
            ProductIngredient.objects.get_or_create(
                product=product,
                ingredient_name=ingredient_name,
                defaults={"explanation": explanation}
            )
    
    # 3. Save Pros
    pros = parsed.get("insights", {}).get("pros", [])
    for pro in pros:
        pro_text = truncate(pro, 1000)
        if pro_text:  # Only save if not empty
            ProductPro.objects.get_or_create(
                product=product,
                pro=pro_text
            )
    
    # 4. Save Cons
    cons = parsed.get("insights", {}).get("cons", [])
    for con in cons:
        con_text = truncate(con, 1000)
        if con_text:  # Only save if not empty
            ProductCon.objects.get_or_create(
                product=product,
                con=con_text
            )
    
    # 5. Save Calories
    calories = parsed.get("calories", {})
    for component, kcal_value in calories.items():
        component_name = truncate(component, 255)
        kcal_val = truncate(kcal_value, 255)
        
        if component_name:  # Only save if component name exists
            ProductCalorie.objects.get_or_create(
                product=product,
                component_name=component_name,
                defaults={"kcal_value": kcal_val}
            )
    
    return product