from rest_framework.views import APIView
from user_manager.serializers import EmployeeProfileSerializer
from django.db.models import Sum, F, ExpressionWrapper, DurationField, Q, Case, When, Value
from datetime import timedelta, datetime, date
from django.utils.timezone import now
from collections import defaultdict
from rest_framework.response import Response
from rest_framework import generics, status
from authentication.custom_auth import *
from utils.helper import Helper
from factory.serializers import ShiftSerializer
from .serializers import *
from .models import *


class BranchScheduleAPIView(APIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.BRANCH_SCHEDULE

    def get(self, request, *args, **kwargs):
        try:
            date = self.kwargs.get('date')
            if not date:
                return Response({'detail': 'Date parameter is required'}, status=status.HTTP_400_BAD_REQUEST)

            date_obj = datetime.strptime(date, '%Y-%m-%d')
            schedules = Schedule.objects.filter(
                                assigned_on=date_obj, 
                                shift__plant=Helper.get_plant_id(request), 
                                is_cancelled=False
                            ).order_by('shift__start_time')

            if not schedules.exists():
                return Response([], status=status.HTTP_200_OK)

            grouped_schedules = defaultdict(list)

            for shift in Shift.objects.filter(plant=Helper.get_plant_id(request), day=date_obj.isoweekday()).order_by('start_time'):
                shift_schedules = schedules.filter(shift=shift)
                for schedule in shift_schedules:
                    grouped_schedules[shift].append(schedule)

            schedule_summary = []
            current_week_start = now().date() - timedelta(days=now().weekday())
            for shift, shift_schedules in grouped_schedules.items():
                shift_data = {
                    "shift": ShiftSerializer(shift).data,
                    "summary": [],
                    "scheduled_employees": defaultdict(list)
                }

                employee_summary = defaultdict(lambda: {"required": 0, "assigned": 0})
                total_pay = 0
                for schedule in shift_schedules:
                    employee = schedule.employee
                    employee_type = employee.role.employee_type
                    employee.total_working_hours_current_week = Schedule.objects.filter(
                        employee=employee,
                        assigned_on__gte=current_week_start,
                        is_cancelled=False
                    ).aggregate(
                        total_hours=Sum(
                            ExpressionWrapper(
                                F('shift__end_time') - F('shift__start_time'),
                                output_field=DurationField()
                            )
                        )
                    )["total_hours"] or timedelta(0)

                    start_datetime = datetime.combine(date_obj, shift.start_time)
                    end_datetime = datetime.combine(date_obj, shift.end_time)
                    shift_hours = (end_datetime - start_datetime).total_seconds() / 3600
                    pay_instance = EmployeePay.objects.get(plant=shift.plant, employee_type=employee_type)
                    pay = pay_instance.pay_per_hour * shift_hours

                    total_seconds = employee.total_working_hours_current_week.total_seconds()

                    if total_seconds / 3600 > 40:
                        overtime_hrs = (total_seconds / 3600) - 40
                        overtime_pay = overtime_hrs * (pay_instance.overtime_extra_pay_percent / 100) * pay_instance.pay_per_hour
                        pay += overtime_pay

                    total_pay += pay


                    data = EmployeeProfileSerializer(employee, context={'request': self.request}).data
                    data["schedule_id"]=schedule.id
                    data["this_week_working_hours"] = employee.total_working_hours_current_week.total_seconds() / 3600 + shift_hours
                    data["pay"] = pay
                    shift_data["scheduled_employees"][Helper.get_employee_type_verbose(employee_type)].append(data)
                    employee_summary[employee_type]["assigned"] += 1

                employee_requirements = EmployeeRequirement.objects.filter(shift=shift)
                for requirement in employee_requirements:
                    employee_type = requirement.employee_type
                    required_count = requirement.count
                    employee_summary[employee_type]["required"] = required_count

                for employee_type, counts in employee_summary.items():
                    shift_data["summary"].append({
                        "employee_type": Helper.get_employee_type_verbose(employee_type),
                        "required": counts["required"],
                        "assigned": counts["assigned"]
                    })
                shift_data['shift']['estimated_pay'] = total_pay
                schedule_summary.append(shift_data)

            return Response(schedule_summary, status=status.HTTP_200_OK)

            
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)


    def post(self, request, *args, **kwargs):
        try:
            date = self.kwargs.get('date')
            if Schedule.objects.filter(assigned_on=date).exists():
                return Response({'detail': 'Schedule already exists for this date'}, status=status.HTTP_400_BAD_REQUEST)
            date = datetime.strptime(date, '%Y-%m-%d')
            day = date.isoweekday()
            plant = Helper.get_plant_id(request)

            shifts = Shift.objects.filter(plant=plant, day=day).order_by('start_time')

            schedule_summary = []

            for shift in shifts:
                shift_data = dict()
                shift_data["shift"] = ShiftSerializer(shift).data
                shift_data["summary"] = []
                shift_data["scheduled_employees"] = dict()
                employee_requirements = EmployeeRequirement.objects.filter(shift=shift)
                total_pay = 0

                for requirement in employee_requirements:
                    required_count = requirement.count
                    employee_type = requirement.employee_type

                    two_weeks_ago = now() - timedelta(weeks=2)
                    three_days_ago = date - timedelta(days=3)
                    current_week_start = now().date() - timedelta(days=now().weekday())

                    available_employees = Employee.objects.filter(
                        role__employee_type=employee_type,
                        employeeavailability__day=day,
                        employeeavailability__start_time__lte=shift.start_time,
                        employeeavailability__end_time__gte=shift.end_time
                    ).exclude(
                        schedule__shift=shift,
                        schedule__assigned_on=date,
                        schedule__is_cancelled=False
                    ).exclude(
                        schedule__assigned_on__in=[
                            three_days_ago, three_days_ago + timedelta(days=1), three_days_ago + timedelta(days=2)
                        ],
                        schedule__is_cancelled=False
                    ).annotate(
                        total_working_hours_last_two_weeks=Sum(
                            ExpressionWrapper(
                                F('schedule__shift__end_time') - F('schedule__shift__start_time'),
                                output_field=DurationField()
                            ),
                            filter=Q(schedule__assigned_on__gte=two_weeks_ago)
                        ),
                        total_working_hours_current_week=Sum(
                            ExpressionWrapper(
                                F('schedule__shift__end_time') - F('schedule__shift__start_time'),
                                output_field=DurationField()
                            ),
                            filter=Q(schedule__assigned_on__gte=current_week_start)
                        )
                    ).order_by('total_working_hours_last_two_weeks')

                    employees_to_schedule = available_employees[:required_count]
                    scheduled_employees = []
                    for employee in employees_to_schedule:

                        schedule = Schedule.objects.create(
                            shift=shift,
                            employee=employee,
                            assigned_on=date
                        )
                        data = EmployeeProfileSerializer(employee, context={'request': self.request}).data

                        if employee.total_working_hours_current_week is None:
                            total_seconds = 0
                        else:
                            total_seconds = employee.total_working_hours_current_week.total_seconds()
                        
                        pay_instance = EmployeePay.objects.get(plant=plant, employee_type=employee.role.employee_type)
                        start_datetime = datetime.combine(date, shift.start_time)
                        end_datetime = datetime.combine(date, shift.end_time)
                        shift_hours = (end_datetime - start_datetime).total_seconds() / 3600
                        data["this_week_working_hours"] = total_seconds / 3600 + shift_hours
                        pay = pay_instance.pay_per_hour * shift_hours 
                        if total_seconds / 3600 > 40:
                            overtime_hrs = total_seconds / 3600 - 40
                            overtime_pay = overtime_hrs * (pay_instance.overtime_extra_pay_percent/100) * pay_instance.pay_per_hour 
                            pay+=overtime_pay
                        data["pay"] = pay
                        total_pay += pay
                        data["schedule_id"]=schedule.id
                        scheduled_employees.append(data)

                    shift_data["scheduled_employees"][Helper.get_employee_type_verbose(employee_type)] = scheduled_employees
                    shift_data["summary"].append({
                        "employee_type": Helper.get_employee_type_verbose(employee_type),
                        "required": required_count,
                        "assigned": len(scheduled_employees),
                    })
                shift_data['shift']['estimated_pay'] = total_pay
                schedule_summary.append(shift_data)

            return Response(schedule_summary, status=status.HTTP_201_CREATED)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    
    def delete(self, request, *args, **kwargs):
        try:
            date = self.kwargs.get('date')
            if not date:
                return Response({'detail': 'Date parameter is required'}, status=status.HTTP_400_BAD_REQUEST)

            date_obj = datetime.strptime(date, '%Y-%m-%d')
            schedules = Schedule.objects.filter(assigned_on=date_obj, shift__plant=Helper.get_plant_id(request))
            for schedule in schedules:
                try:
                    schedule_request = ScheduleRequest.objects.get(shift=schedule.shift, date=schedule.assigned_on, employee_type=schedule.employee.role.employee_type)
                    schedule_request.delete()
                except ScheduleRequest.DoesNotExist:
                    pass
            schedules.delete()
            return Response({}, status=status.HTTP_204_NO_CONTENT)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class EmployeeScheduleAPIView(generics.ListCreateAPIView, generics.DestroyAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.EMPLOYEE_SCHEDULE
    serializer_class = ScheduleSerializer
    
    def destroy(self, request, *args, **kwargs):
        try:
            instance = Schedule.objects.get(id=self.kwargs.get('id'))
            shift=instance.shift
            date=instance.assigned_on
            employee=instance.employee
            self.perform_destroy(instance)
            try:
                schedule_request = ScheduleRequest.objects.get(shift=shift, date=date, assigned_employee=employee)
                schedule_request.assigned_employee=None
                schedule_request.save()
            except ScheduleRequest.DoesNotExist:
                pass
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def get_queryset(self):
        if self.request.user.is_owner:
            return Schedule.objects.filter(assigned_on=self.kwargs.get('id'), shift__plant=Helper.get_plant_id(self.request), is_cancelled=False).order_by('shift__start_time')
        return Schedule.objects.filter(assigned_on=self.kwargs.get('id'), employee=self.request.user, is_cancelled=False).order_by('shift__start_time')
    
    def create(self, request, *args, **kwargs):
        Schedule.objects.create(
            shift_id=request.data.get('shift'),
            employee_id=request.data.get('employee'),
            assigned_on=self.kwargs.get('id')
        )
        return Response({'detail': 'Success'}, status=status.HTTP_201_CREATED)


class EmployeeEarningAPIView(APIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.EMPLOYEE_EARNING

    def get(self, request, *args, **kwargs):
        try:
            today = date.today()
            current_week_start = now().date() - timedelta(days=now().weekday())

            if request.user.is_owner:
                return Response({
                    'daily_details': [],
                    'total_hours': 0.0,
                    'overtime_hours': 0.0,
                    'total_pay': 0.0,
                    'overtime_pay': 0.0,
                    'grand_total_pay': 0.0
                }, status=status.HTTP_200_OK)

            employee = request.user
            employee_pay = EmployeePay.objects.get(plant=employee.plant, employee_type=employee.role.employee_type)
            hourly_rate = employee_pay.pay_per_hour
            overtime_percent = employee_pay.overtime_extra_pay_percent

            schedules = Schedule.objects.filter(
                employee=employee,
                punch_in__isnull=False,
                punch_out__isnull=False,
                is_cancelled=False
            ).annotate(
                working_hours=ExpressionWrapper(
                    F('punch_out') - F('punch_in'),
                    output_field=DurationField(),
                ),
                filter=Q(assigned_on__gte=current_week_start)
            ).values('assigned_on', 'working_hours')

            result = []
            total_hours = 0

            for entry in schedules:
                hours = entry['working_hours'].total_seconds() / 3600
                total_hours += hours
                result.append({
                    'date': entry['assigned_on'],
                    'hours': round(hours, 2),
                    'pay': round(hours * hourly_rate, 2)
                })

            overtime_extra_pay_percent = employee_pay.overtime_extra_pay_percent
            overtime_hours = max(0, total_hours - 40)
            overtime_pay = overtime_hours * (overtime_extra_pay_percent * hourly_rate) / 100
            return Response({
                'daily_details': result,
                'total_hours': round(total_hours, 2),
                'overtime_hours': round(overtime_hours, 2),
                'total_pay': round(total_hours * hourly_rate, 2),
                'overtime_pay': round(overtime_pay, 2),
                'grand_total_pay': round((total_hours * hourly_rate) + overtime_pay, 2)
            }, status=status.HTTP_200_OK)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class PunchInOutAPIView(APIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.PUNCH_IN_OUT

    def get(self, request, *args, **kwargs):
        try:
            date = self.kwargs.get('date')
            date = datetime.strptime(date, '%Y-%m-%d')
            today = datetime.now().date()
            current_time = datetime.now().time()
            if date.date() > today:
                return Response({'detail': 'Future dates are not allowed'}, status=status.HTTP_400_BAD_REQUEST)
            schedules = Schedule.objects.filter(
                Q(
                    punch_in__isnull=True,
                    shift__start_time__lte=(datetime.combine(datetime.today(), current_time) - timedelta(minutes=15)).time()
                ) |
                Q(
                    punch_out__isnull=True,
                    shift__end_time__lte=(datetime.combine(datetime.today(), current_time) - timedelta(minutes=15)).time()
                ),
                is_cancelled=False, shift__plant__id=Helper.get_plant_id(self.request),
            ).select_related('shift', 'employee')
            grouped_data = defaultdict(list)
            for schedule in schedules:
                grouped_data[schedule.shift].append({
                    "employee": EmployeeProfileSerializer(schedule.employee, context={'request': self.request}).data,
                    "punch_in": schedule.punch_in,
                    "punch_out": schedule.punch_out,
                })
            grouped_dict = {shift: employees for shift, employees in grouped_data.items()}

            punch_in_out_miss = [
                {"shift": ShiftSerializer(shift).data, "employees": employees}
                for shift, employees in grouped_dict.items()
            ]
            return Response(punch_in_out_miss, status=status.HTTP_200_OK)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def patch(self, request, *args, **kwargs):
        try:
            try:
                employee = Employee.objects.get(mobile_number=request.data.get('mobile_number'))
            except Employee.DoesNotExist:
                return Response({'detail': 'Employee does not exist'}, status=status.HTTP_404_NOT_FOUND)
            shift = Shift.objects.get(id=request.data.get('shift'))
            try:
                schedule = Schedule.objects.get(employee=employee, shift=shift, assigned_on=kwargs.get('date'), is_cancelled=False)
            except Schedule.DoesNotExist:
                return Response({'detail' : 'Schedule not found'}, status=status.HTTP_404_NOT_FOUND)
            punch_in_time = request.data.get('punch_in')
            punch_out_time = request.data.get('punch_out')
            if punch_in_time and punch_out_time:
                return Response({'detail': "Both punch in and punch out can't be given together"})
            if punch_in_time:
                if not schedule.punch_in:
                    schedule.punch_in = punch_in_time
                    schedule.save()
                else:
                    return Response({'detail': 'Already punch in'}, status=status.HTTP_400_BAD_REQUEST)
            else:
                if not schedule.punch_in:
                    return Response({'detail': 'Punch In first'}, status=status.HTTP_400_BAD_REQUEST)
                elif not schedule.punch_out:
                    schedule.punch_out = punch_out_time
                    schedule.save()
                else:
                    return Response({'detail': 'Already punch out'}, status=status.HTTP_400_BAD_REQUEST)
            return Response({'detail': 'Success'}, status=status.HTTP_200_OK)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class AvailableEmployeesView(APIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.AVAILABLE_EMPLOYEES

    def get(self, request, *args, **kwargs):
        try:
            shift_id = request.query_params.get('shift')
            shift = Shift.objects.get(id=shift_id)
            employee_type = request.query_params.get('employee_type')
            date = self.kwargs.get('date')
            date = datetime.strptime(date, '%Y-%m-%d')
            day = date.isoweekday()
            available_employees = EmployeeAvailability.objects.filter(
                day=day,
                start_time__lte=shift.start_time,
                end_time__gte=shift.end_time,
                employee__role__employee_type=Helper.get_employee_type_no(employee_type)
            ).exclude(
                employee__schedule__shift=shift,
                employee__schedule__assigned_on=date,
                employee__schedule__is_cancelled=False
            ).values_list('employee', flat=True)
            employees = Employee.objects.filter(id__in=available_employees).order_by('first_name')
            serializer = EmployeeProfileSerializer(employees, context={'request': self.request}, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ScheduleCancelRequestAPIView(generics.ListCreateAPIView, generics.UpdateAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    serializer_class = ScheduleCancelRequestSerializer
    queryset = ScheduleCancelRequest.objects.all()
    functionality_type = FunctionalityType.CANCEL_REQUEST
    lookup_field = 'id'

    def get(self, request, *args, **kwargs):
        if request.user.is_owner:
            queryset = ScheduleCancelRequest.objects.filter(schedule__shift__plant=Helper.get_plant_id(request)).order_by('-requested_at')
        else:
            queryset=ScheduleCancelRequest.objects.filter(schedule__employee=request.user).order_by('-requested_at')
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def create(self, request, *args, **kwargs):
        if ScheduleCancelRequest.objects.filter(schedule__id=request.data.get('schedule')).exists():
            return Response({'detail' : 'Already requested for this schedule'}, status=status.HTTP_400_BAD_REQUEST)
        return super().create(request, *args, **kwargs)


class ScheduleCancelRequestReceivedAPIView(generics.ListAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    serializer_class = ScheduleCancelRequestSerializer
    functionality_type = FunctionalityType.CANCEL_REQUEST_RECEIVE

    def get_queryset(self):
        if self.request.user.is_owner:
            return ScheduleCancelRequest.objects.filter(
                    schedule__employee__plant__id=Helper.get_plant_id(self.request),
                    schedule__employee__role__employee_type=EmployeeType.MANAGER
                ).order_by('-requested_at')
        else:
            return ScheduleCancelRequest.objects.filter(
                    schedule__employee__plant__id=Helper.get_plant_id(self.request),
                ).exclude(
                    schedule__employee__role__employee_type=EmployeeType.MANAGER
                ).order_by('-requested_at')

    
class ScheduleRequestAPIView(APIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.SCHEDULE_REQUEST

    def get(self, request, *args, **kwargs):
        try:
            if request.user.is_owner:
                queryset = ScheduleRequest.objects.filter(shift__plant=Helper.get_plant_id(request)).order_by('shift__start_time')
            else:
                queryset=ScheduleRequest.objects.filter(employee_type=request.user.role.employee_type).order_by('shift__start_time')
            serializer=ScheduleRequestSerializer(queryset, many=True, context={'request': self.request})
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def post(self, request, *args, **kwargs):
        try:
            ScheduleRequest.objects.create(
                shift_id=request.data.get('shift'),
                date=request.data.get('date'),
                employee_type=Helper.get_employee_type_no(request.data.get('employee_type'))
            )
            return Response({'detail': 'Requested Successfully'}, status=status.HTTP_201_CREATED)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
    
    def patch(self, request, *args, **kwargs):
        try:
            schedule_request = ScheduleRequest.objects.get(id=kwargs.get('id'))
            if schedule_request.assigned_employee:
                return Response({'detail': 'Already filled this shift'}, status=status.HTTP_400_BAD_REQUEST)
            if schedule_request.is_eligible(self.request.user):
                schedule_request.assigned_employee = request.user
                schedule_request.save()
                return Response({'detail': 'Success'}, status=status.HTTP_200_OK)
            else:
                return Response({'detail': 'You are not eligible for this schedule'}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

class ScheduleAddtionalInfo(APIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.BRANCH_SCHEDULE

    def get(self, request, *args, **kwargs):
        try:
            month = request.query_params.get('month')
            year = request.query_params.get('year')
            dates_with_schedules = Schedule.objects.filter(
                assigned_on__year=year, assigned_on__month=month
            ).order_by('assigned_on').values_list('assigned_on', flat=True).distinct()
            return Response(dates_with_schedules, status=status.HTTP_200_OK)

        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)