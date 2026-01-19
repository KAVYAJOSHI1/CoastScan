from django.db import models

class SandSample(models.Model):
    device_id = models.CharField(max_length=50, default='unknown')
    timestamp = models.DateTimeField()
    image = models.ImageField(upload_to='sand_images/', null=True, blank=True)
    
    # The Metrics You Want (D30 ADDED HERE)
    d10 = models.FloatField(default=0.0)
    d30 = models.FloatField(default=0.0)  # <--- NEW FIELD
    d50 = models.FloatField(default=0.0)
    d60 = models.FloatField(default=0.0)
    
    sand_type = models.CharField(max_length=50, default="Unknown")
    
    # Sensor Values
    lidar_distance_mm = models.FloatField(default=0.0)
    environment_temp_c = models.FloatField(default=0.0)
    tilt_degree = models.FloatField(default=0.0)
    
    # Other metadata
    prediction_confidence = models.FloatField(default=0.0)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    full_metadata = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return f"{self.device_id} - {self.timestamp}"
