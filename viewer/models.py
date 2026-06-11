from django.db import models
import os
import json

class AnswerSheet(models.Model):
    pdf_file = models.FileField(upload_to='uploads/')
    uploaded_at = models.DateTimeField(auto_now_add=True)
    original_filename = models.CharField(max_length=255)

    def __str__(self):
        return self.original_filename

class BoundaryRegion(models.Model):
    REGION_TYPES = [
        ('roll_no', 'Roll Number'),
        ('name', 'Student Name'),
        ('answer_1', 'Answer 1'),
        ('answer_2', 'Answer 2'),
        ('answer_3', 'Answer 3'),
        ('answer_4', 'Answer 4'),
        ('answer_5', 'Answer 5'),
        ('custom', 'Custom'),
    ]
    answer_sheet = models.ForeignKey(AnswerSheet, on_delete=models.CASCADE, related_name='regions')
    label = models.CharField(max_length=100)
    region_type = models.CharField(max_length=50, choices=REGION_TYPES, default='custom')
    x = models.IntegerField()
    y = models.IntegerField()
    w = models.IntegerField()
    h = models.IntegerField()
    page_number = models.IntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    def get_region_display_name(self):
        if self.region_type == 'roll_no': return 'Roll Number'
        if self.region_type == 'name': return 'Student Name'
        if self.region_type == 'custom': return 'Custom'
        if self.region_type.startswith('answer_'):
            parts = self.region_type[7:].split('_')
            if len(parts) >= 2:
                return f'Answer {parts[0]} · Sub {parts[1]}'
            return f'Answer {parts[0]}'
        return self.region_type

    def __str__(self):
        return f"{self.label} ({self.x}, {self.y}, {self.w}, {self.h})"

class ProcessJob(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('running', 'Running'),
        ('done', 'Done'),
        ('error', 'Error'),
    ]
    answer_sheet = models.ForeignKey(AnswerSheet, on_delete=models.CASCADE, related_name='jobs')
    job_type = models.CharField(max_length=50)   # 'extract_rolls' or 'get_images_csv'
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    result_json = models.TextField(default='{}')  # stores results / error
    output_folder = models.CharField(max_length=500, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    def get_result(self):
        return json.loads(self.result_json)

    def set_result(self, data):
        self.result_json = json.dumps(data)
