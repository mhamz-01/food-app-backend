from urllib import request as urlrequest
from urllib.error import HTTPError, URLError
import json
from rest_framework.permissions import IsAuthenticated
import re
from rest_framework.response import Response
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.throttling import UserRateThrottle
from .throttles import GeminiScanDailyThrottle, GeminiFetchDailyThrottle
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView
from rest_framework import status
from google import genai
from dotenv import load_dotenv
import os, requests
import time
import base64
from products.views import save_product_from_response
from accounts.views import add_product_to_history
from accounts.models import ScanStatistics
from products.models import (
    ProductInfo, ProductIngredient, ProductPro, ProductCon, ProductCalorie
)

load_dotenv()
client = genai.Client(api_key=os.getenv("GOOGLE_API_KEY"))
gemini_model = "gemini-2.5-flash"


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([GeminiFetchDailyThrottle])
def fetch_and_format_product(request):
    image = request.FILES.get("image")
    barcode = None
    if image:
        img_bytes = image.read()
        barcode = get_barcode_from_image(img_bytes)

    if not barcode:
        barcode = request.data.get("barcode")
    
    if not barcode:
        return Response({"error": "No barcode found"}, status=400)
    
    try:
        product = ProductInfo.objects.get(barcode=barcode)
        # Build JSON response from DB only, do not update or modify fields
        parsed = {
            "barcode": product.barcode,
            "product_name": product.product_name,
            "image_url": product.image_url,
            "ingredients": [
                {"name": ing.ingredient_name, "explanation": ing.explanation}
                for ing in ProductIngredient.objects.filter(product=product)
            ],
            "insights": {
                "pros": [p.pro for p in ProductPro.objects.filter(product=product)],
                "cons": [c.con for c in ProductCon.objects.filter(product=product)],
            },
            "calories": {
                cal.component_name: cal.kcal_value
                for cal in ProductCalorie.objects.filter(product=product)
            }
        }
        # Secure endpoint: only premium users can view calories
        if not (request.user.is_authenticated and request.user.is_premium):
            parsed["calories"] = {}
            
        add_product_to_history(request.user, product)
        # Track scan statistics
        if hasattr(request, 'user') and request.user.is_authenticated:
            ScanStatistics.objects.create(user=request.user)
        return Response({"response": parsed})
    except ProductInfo.DoesNotExist:
        # If product not in DB, fetch from external source and use Gemini
        product_data = fetch_product(barcode)
        if product_data.get("error") and product_data.get("status") == 404:
            return Response(
                {"error": "Product not found in OpenFoodFacts database."},
                status=404
            )

        prompt = """
            You are an experienced nutritionist and UI-aware data formatter.

            Given:

            A JSON object containing product details.

            A reference layout (described below).

            Reference layout: a clean, modern food app design that shows:

            • Product name and image at the top
            • Ingredients with short explanations of their purpose or benefit
            • Clear pros and cons
            • Calorie breakdown per main ingredient

            Your task:

            Transform the product data into this layout style.

            Return a valid JSON object only, with these keys:
            
            • "product_name" → string, the product’s name.
            • "image_url" → string, link to the product image.
            • "ingredients" → list of objects, each with:
                - "name" → ingredient name
                - "explanation" → short description of purpose or benefit
            • "insights" → object with:
                - "pros" → list of short pros
                - "cons" → list of short cons
            • "calories" → object mapping main ingredients to energy values in kcal (format: "ingredient_name": "value kcal")

            Requirements:

            • Keep the output clean, factual, and strictly valid JSON.
            • Do not include markdown, commentary, or any extra text outside the JSON.
            • Follow the example format exactly, including structure and naming conventions.
            """

        contents = [
            {"text": f"{prompt}\n\nProduct Data:\n{json.dumps(product_data, indent=2)}"}
        ]

        response = client.models.generate_content(
            model = gemini_model,
            contents = contents,
        )

        raw = response.text
        cleaned = re.sub(r"^(?:```json|```)$", "", raw, flags=re.MULTILINE).strip()

        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, str):
                parsed = json.loads(parsed)
        except json.JSONDecodeError:
            parsed = {"raw_text": cleaned}

        product_name = parsed.get("product_name")
        product_image_url = get_serpapi_image(product_name) if product_name else None
        parsed["image_url"] = product_image_url

        parsed["barcode"] = barcode
        product = save_product_from_response(parsed)
        # Secure endpoint: only premium users can view calories
        if not (request.user.is_authenticated and request.user.is_premium):
            parsed["calories"] = {}
            
        add_product_to_history(request.user, product)
        # Track scan statistics
        if hasattr(request, 'user') and request.user.is_authenticated:
            ScanStatistics.objects.create(user=request.user)
        return Response({
            "response": parsed
        })

@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([GeminiScanDailyThrottle])
def format_product_from_image(request):
    prompt = """
        You are an experienced nutritionist and UI-aware data formatter.

        Given:
        1. An image of a product label or nutritional facts table.

        Reference layout: a clean, modern food app design that shows:
        • Product name and image at the top
        • Ingredients with short explanations of their purpose or benefit
        • Clear pros and cons
        • Calorie breakdown per main ingredient

        Your task:
        - Use OCR to extract the product name, ingredients, and nutrition information from the image.
        - Structure all information following the reference layout style.
        - Return a valid JSON object only, with these keys:
            • "product_name" → string, the product’s name
            • "image_url" → string, link to the product image
            • "ingredients" → list of objects, each with:
                - "name" → ingredient name
                - "explanation" → short description of purpose or benefit
            • "insights" → object with:
                - "pros" → list of short pros
                - "cons" → list of short cons
            • "calories" → object mapping main ingredients to energy values in kcal (format: "ingredient_name": "value kcal")

        Requirements:
        - Keep the output factual, concise, and strictly valid JSON.
        - Do not include markdown, commentary, or any extra text outside the JSON.
        - Follow the structure and naming conventions exactly as in the example.
        """
    
    # Get both images from request
    image1 = request.FILES.get("image1")
    image2 = request.FILES.get("image2")
    
    if not image1 or not image2:
        return Response(
            {"error": "Both image1 and image2 are required"},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    # Read both images
    img1_bytes = image1.read()
    img2_bytes = image2.read()

    # Barcode extraction: try image2 first (barcode-only), then image1 (ingredients+barcode)
    barcode = get_barcode_from_image(img2_bytes)
    if not barcode or len(barcode) < 8:
        barcode = get_barcode_from_image(img1_bytes)

    if barcode and len(barcode) >= 8:
        try:
            product = ProductInfo.objects.get(barcode=barcode)
            # Build JSON response from DB only, do not update or modify fields
            parsed = {
                "barcode": product.barcode,
                "product_name": product.product_name,
                "image_url": product.image_url,
                "ingredients": [
                    {"name": ing.ingredient_name, "explanation": ing.explanation}
                    for ing in ProductIngredient.objects.filter(product=product)
                ],
                "insights": {
                    "pros": [p.pro for p in ProductPro.objects.filter(product=product)],
                    "cons": [c.con for c in ProductCon.objects.filter(product=product)],
                },
                "calories": {
                    cal.component_name: cal.kcal_value
                    for cal in ProductCalorie.objects.filter(product=product)
                }
            }
            # Secure endpoint: only premium users can view calories
            if not (request.user.is_authenticated and request.user.is_premium):
                parsed["calories"] = {}
                
            add_product_to_history(request.user, product)
            # Track scan statistics
            if hasattr(request, 'user') and request.user.is_authenticated:
                ScanStatistics.objects.create(user=request.user)
            return Response({"response": parsed})
        except ProductInfo.DoesNotExist:
            pass  # If not found, fall through to Gemini logic

    # Ingredient extraction: always use image1 (ingredients+barcode)
    image1_data = base64.b64encode(img1_bytes).decode("utf-8")

    contents = [
        {
            "role": "user",
            "parts": [
                {"text": prompt},
                {
                    "inline_data": {
                        "mime_type": "image/jpeg",
                        "data": image1_data
                    }
                },
            ],
        }
    ]

    response = client.models.generate_content(
        model = gemini_model,
        contents = contents,
    )

    raw = response.text
    cleaned = re.sub(r"^(?:```json|```)$", "", raw, flags=re.MULTILINE).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, str):
            parsed = json.loads(parsed)
    except json.JSONDecodeError:
        parsed = {"raw_text": cleaned}

    product_name = parsed.get("product_name")
    product_image_url = get_serpapi_image(product_name) if product_name else None
    parsed["image_url"] = product_image_url

    parsed["barcode"] = barcode if barcode and len(barcode) >= 8 else None
    product = save_product_from_response(parsed)
    # Secure endpoint: only premium users can view calories
    if not (request.user.is_authenticated and request.user.is_premium):
        parsed["calories"] = {}
        
    add_product_to_history(request.user, product)
    # Track scan statistics
    if hasattr(request, 'user') and request.user.is_authenticated:
        ScanStatistics.objects.create(user=request.user)
    return Response({
        "response": parsed
    })


def get_barcode_from_image(image_bytes):

    prompt = """
        You are an expert OCR and barcode recognition system.
        You will be given an image that contains a barcode.
        Your job:
        1. Detect and extract only the barcode number (UPC, EAN, or similar format) from the image.
        2. Return it as clean, plain text digits — no formatting, symbols, or extra text.
        3. Output only the barcode number, not JSON or any explanation.
    """

    image_data = base64.b64encode(image_bytes).decode("utf-8")

    contents = [
        {
            "role": "user",
            "parts": [
                {"text": prompt},
                {
                    "inline_data": {
                        "mime_type": "image/jpeg",
                        "data": image_data
                    }
                },
            ],
        }
    ]

    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=contents,
        )
    except Exception as e:
        # Log or handle Gemini API errors
        print(f"Gemini API error: {e}")
        return None

    try:
        raw = response.text.strip() if response and response.text else ""
        cleaned = re.sub(r"[^\d]", "", raw)
        return cleaned or None
    except Exception as e:
        # Log or handle decoding/regex errors
        print(f"Barcode extraction error: {e}")
        return None

def fetch_product(barcode: str):
    fields = "product_name,ingredients,nutriments"
    api_url = f"https://world.openfoodfacts.net/api/v2/product/{barcode}?fields={fields}"
    print("Fetching:", api_url)

    try:
        with urlrequest.urlopen(api_url, timeout=10) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            raw = response.read().decode(charset)
            data = json.loads(raw)
            return data
    except HTTPError as e:
        return {
            "error": True,
            "detail": "Upstream API error",
            "status": e.code,
        }
    except URLError:
        return {
            "error": True,
            "detail": "Failed to reach OpenFoodFacts API",
        }
    except json.JSONDecodeError:
        return {
            "error": True,
            "detail": "Invalid JSON from OpenFoodFacts",
        }


def get_serpapi_image(product_name):
    api_key = os.getenv("SERPAPI_KEY")
    if not api_key:
        raise ValueError("SERPAPI_KEY not found in environment variables")

    params = {
        "engine": "google_images",
        "q": product_name,
        "ijn": "0",
        "api_key": api_key,
    }

    res = requests.get("https://serpapi.com/search.json", params=params)
    res.raise_for_status()
    data = res.json()

    images = data.get("images_results", [])
    if images:
        return images[0].get("original") or images[0].get("thumbnail")

    return None

@api_view(["GET"])
@permission_classes([AllowAny])
def get_product_details(request):
    """
    Fetch detailed product information from database by barcode.
    Used when user clicks on a product in their history.
    """
    barcode = request.query_params.get('barcode')
    
    if not barcode:
        return Response(
            {"error": "Barcode parameter is required"},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        product = ProductInfo.objects.get(barcode=barcode)
        
        # Build JSON response from DB
        parsed = {
            "barcode": product.barcode,
            "product_name": product.product_name,
            "image_url": product.image_url,
            "ingredients": [
                {"name": ing.ingredient_name, "explanation": ing.explanation}
                for ing in ProductIngredient.objects.filter(product=product)
            ],
            "insights": {
                "pros": [p.pro for p in ProductPro.objects.filter(product=product)],
                "cons": [c.con for c in ProductCon.objects.filter(product=product)],
            },
            "calories": {
                cal.component_name: cal.kcal_value
                for cal in ProductCalorie.objects.filter(product=product)
            }
        }
        
        # Secure endpoint: only premium users can view calories
        if not (request.user.is_authenticated and request.user.is_premium):
            parsed["calories"] = {}
            
        return Response({"response": parsed}, status=status.HTTP_200_OK)
    
    except ProductInfo.DoesNotExist:
        return Response(
            {"error": "Product not found"},
            status=status.HTTP_404_NOT_FOUND
        )
    except Exception as e:
        return Response(
            {"error": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )