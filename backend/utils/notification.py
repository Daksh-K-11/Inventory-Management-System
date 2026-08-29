from firebase_admin import messaging

class Notification:
    
    @staticmethod
    def send_push_notification(user, title, body):
        fcm_token = user.fcm_token
        if fcm_token:
            message = messaging.Message(
                        notification=messaging.Notification(
                            title= title,
                            body= body
                        ),
                        token=fcm_token,
                        data=None,
                        android=messaging.AndroidConfig(
                            priority='high',
                            notification=messaging.AndroidNotification(
                                visibility='public',
                                default_vibrate_timings=True,  
                                default_sound=True,
                            )
                        ),
                    )
            try:
                messaging.send(message)
            except Exception as e:
                print(e)

    @staticmethod
    def send_multicast_push_notification(queryset, title, body):
        fcm_tokens = queryset.filter(fcm_token__isnull=False).values_list('fcm_token', flat=True)
        if len(fcm_tokens)!=0:
            message = messaging.MulticastMessage(
                        notification=messaging.Notification(
                            title= title,
                            body= body
                        ),
                        tokens=fcm_tokens,
                        data=None,
                        android=messaging.AndroidConfig(
                            priority='high',
                            notification=messaging.AndroidNotification(
                                visibility='public',
                                default_vibrate_timings=True,  
                                default_sound=True,
                            )
                        ),
                    )
            try:
                messaging.send_each_for_multicast(message)
            except Exception as e:
                print(e)
