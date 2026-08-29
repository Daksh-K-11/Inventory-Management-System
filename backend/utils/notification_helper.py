from user_manager.models import *
from django.db.models.signals import post_delete, post_save
from .notification import *
from .types import EmployeeType


class NotificationHelper:
    @staticmethod
    def send_notification_regarding_machine_condition(instance):
        try:
            users = Employee.objects.filter(branch=instance.machine.branch, role__employee_type=EmployeeType.MANAGER)
            if instance.evening_value > instance.machine.upper_bound or instance.evening_value < instance.machine.lower_bound:
                Notification.send_multicast_push_notification(
                        users, 
                        "Machine needs attention!!", 
                        f"Machine- {instance.machine.name} recorded abnormal value this evening ({instance.evening_value})"
                    )
            elif instance.afternoon_value > instance.machine.upper_bound or instance.afternoon_value < instance.machine.lower_bound:
                Notification.send_multicast_push_notification(
                        users, 
                        "Machine needs attention!!", 
                        f"Machine- {instance.machine.name} recorded abnormal value this afternoon ({instance.evening_value})"
                    )
            elif instance.morning_value > instance.machine.upper_bound or instance.morning_value < instance.machine.lower_bound:
                Notification.send_multicast_push_notification(
                        users, 
                        "Machine needs attention!!", 
                        f"Machine- {instance.machine.name} recorded abnormal value this morning ({instance.evening_value})"
                    )
        except Exception as e:
            print(e)
            print("failed to send notification")

    @staticmethod
    def send_schedule_notification(sender, instance, created, **kwargs):
        try:
            if kwargs.get('signal') == post_save:
                if created:
                    Notification.send_push_notification(
                            user=instance.employee, 
                            title=f"Schedule assigned on {instance.assigned_on}", 
                            body=f"Shift: {str(instance.shift)}"
                        )
                else:
                    if instance.punch_in or instance.punch_out:
                        Notification.send_push_notification(
                                user=instance.employee, 
                                title=f"Punch {'Out' if instance.punch_out else 'In'} done on {instance.assigned_on}", 
                                body=f"Shift: {str(instance.shift)}"
                            )
                    else:
                        Notification.send_push_notification(
                                user=instance.employee, 
                                title=f"Schedule updated on {instance.assigned_on}", 
                                body=f"Shift: {str(instance.shift)}"
                            )
            elif kwargs.get('signal') == post_delete:
                Notification.send_push_notification(
                        user=instance.employee, 
                        title=f"Schedule cancelled on {instance.assigned_on}", 
                        body=f"Shift: {str(instance.shift)}"
                    )
        except Exception as e:
            print(e)

    @staticmethod
    def send_cancel_notificaions(sender, instance, created, **kwargs):
        try:
            if created:
                is_manager = instance.schedule.employee.role.employee_type == EmployeeType.MANAGER
                branch = instance.schedule.employee.branch
                if is_manager:
                    user = Owner.objects.get(restaurant__branch=branch)
                    Notification.send_push_notification(
                            user=user, 
                            title="Schedule cancel request", 
                            body=f"Shift: {str(instance.schedule.shift) - instance.schedule.assigned_on} \n Employee: {str(instance.schedule.employee)} \n Branch: {str(branch)}"
                        )
                else:
                    users = Employee.objects.filter(branch=branch, role__employee_type=EmployeeType.MANAGER)
                    Notification.send_multicast_push_notification(
                            queryset=users, 
                            title="Schedule cancel request", 
                            body=f"Shift: {str(instance.schedule.shift) - instance.schedule.assigned_on} \n Employee: {str(instance.schedule.employee)}"
                        )
            else:
                Notification.send_push_notification(
                        user=instance.schedule.employee,
                        title=f"Your schedule cancel request has been {'rejected' if not instance.is_approved else 'approved'}",
                        body=f"{str(instance.schedule.shift) - instance.schedule.assigned_on}"
                    )
        except Exception as e:
            print(e)    

    @staticmethod
    def send_schedule_request_notification(sender, instance, created, **kwargs):
        try:
            if created:
                shift = instance.shift
                from schedule.models import Schedule
                available_employees = Schedule.objects.exclude(
                    shift=instance.shift,
                    assigned_on=instance.date,
                    is_cancelled=False
                ).filter(employee__role__employee_type=instance.employee_type).values_list('employee', flat=True)
                employees = Employee.objects.filter(id__in=available_employees)
                Notification.send_multicast_push_notification(
                        queryset=employees, 
                        title=f"Schedule request on {instance.date}",
                        body=str(shift)
                    )
        except Exception as e:
            print(e)