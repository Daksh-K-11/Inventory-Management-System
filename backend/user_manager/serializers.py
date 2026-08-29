from rest_framework import serializers
from .models import *
from factory.serializers import *

class BaseUserSerializer(serializers.ModelSerializer):

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation.pop('fcm_token', None)
        return representation
    class Meta:
        model = BaseUser
        exclude = ('password',)
        

class EmployeeProfileSerializer(serializers.ModelSerializer):
    employee_type = serializers.SerializerMethodField()    
    
    def get_employee_type(self, employee):
        return employee.role.get_employee_type_display()
    
    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation.pop('role', None)
        representation.pop('plant', None)
        representation.pop('branch', None)
        representation.pop('fcm_token', None)
        return representation

    class Meta:
        model = Employee 
        exclude = ('password', 'salary')


class EmployeeAvailabilitySerializer(serializers.ModelSerializer):
    employee = BaseUserSerializer()
    day = serializers.SerializerMethodField()

    def get_day(self, availability):
        return availability.get_day_display()
    
    def to_representation(self, instance):
        representation = super().to_representation(instance)
        if not self.context['request'].user.is_owner:
            representation.pop('employee', None)
        return representation
    
    class Meta:
        model = EmployeeAvailability
        fields = '__all__'