from rest_framework.throttling import UserRateThrottle

class GeminiScanDailyThrottle(UserRateThrottle):
    scope = "gemini_scan_daily"
    
    def allow_request(self, request, view):
        # Premium users bypass all rate limits
        if request.user.is_authenticated and request.user.is_premium:
            return True
        return super().allow_request(request, view)
        
    def get_cache_key(self, request, view):
        if not request.user.is_authenticated:
            return None
        
        ident = request.user.pk
        return self.cache_format % {
            'scope': self.scope,
            'ident': ident
        }

class GeminiFetchDailyThrottle(UserRateThrottle):
    scope = "gemini_fetch_daily"
    
    def allow_request(self, request, view):
        # Premium users bypass all rate limits
        if request.user.is_authenticated and request.user.is_premium:
            return True
        return super().allow_request(request, view)
        
    def get_cache_key(self, request, view):
        if not request.user.is_authenticated:
            return None
        
        ident = request.user.pk
        return self.cache_format % {
            'scope': self.scope,
            'ident': ident
        }