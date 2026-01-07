from django.utils import timezone
from .models import Usuario
from datetime import timedelta

class ActiveUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        if request.user.is_authenticated:
            # Check if we need to update the timestamp
            now = timezone.now()
            last_touch = request.session.get('last_touch')
            
            should_update = True
            if last_touch:
                # Convert string ISO format back to datetime if necessary (though session storage handles this specifically depending on serializer)
                # Usually simple comparison works if we store as string or checks. 
                # Simplest throttling:
                # If 'last_touch' is less than 60 seconds ago, skip.
                try:
                    # Assuming we store timestamp, or just rely on a simple counter approach? 
                    # Better: Parse the ISO string if JSON serializer is used, or use the object if Pickle.
                    # Standard Django session serializer is JSON in newer versions.
                    pass 
                except:
                    pass
            
            # Simple Logic: We trust the session expiry for exactness, but for "Real Time" status, we update DB.
            # To avoid DB writes on EVERY request (static files, polling), we throttle.
            
            # Using session directly as a cache bucket
            last_touch_str = request.session.get('last_active_timestamp')
            
            update_db = False
            if not last_touch_str:
                update_db = True
            else:
                try:
                    last_touch_dt = timezone.datetime.fromisoformat(last_touch_str)
                    if (now - last_touch_dt).total_seconds() > 60: # 1 minute throttle
                        update_db = True
                except ValueError:
                    update_db = True

            if update_db:
                try:
                    # Update without triggering full save() signals if possible, or just standard save
                    # We accept .save() overhead for now as it's once per minute per user.
                    Usuario.objects.filter(user=request.user).update(ultimo_acceso=now)
                    request.session['last_active_timestamp'] = now.isoformat()
                except Exception as e:
                    # Generic catch to prevent crashing if DB is not synced (e.g., missing column)
                    print(f"Warning: Could not update active user timestamp: {e}")
                    # Do NOT crash the request
                    pass

        return response
