# fight_utils.py
import cv2
import torch
import numpy as np
import torchvision
from torchvision.models.video import MC3_18_Weights
import torch.nn as nn
import albumentations as A

# Device setup
device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
CLASSES_LIST = ['fight', 'noFight']
SEQUENCE_LENGTH = 16

# Preprocessing transform (resize, normalize)
def transform_():
    return A.Compose([
        A.Resize(128, 171, always_apply=True),
        A.CenterCrop(112, 112, always_apply=True),
        A.Normalize(
            mean=[0.43216, 0.394666, 0.37645],
            std=[0.22803, 0.22145, 0.216989],
            always_apply=True
        )
    ])

# Load fight detection model
def loadModel(model_path="fight_model.pth"):
    model = torchvision.models.video.mc3_18(weights=None)  # no pretrained, we load our own weights
    num_ftrs = model.fc.in_features
    model.fc = nn.Linear(num_ftrs, 2)  # 2 classes: fight / noFight
    state_dict = torch.load(model_path, map_location=device)
    model.load_state_dict(state_dict)
    model.to(device)
    model.eval()
    return model

# Predict fight/noFight from a sequence of frames
def streaming_framesInference(model, frames):
    clips = []
    transform = transform_()
    for frame in frames:
        image = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        frame = transform(image=image)['image']
        clips.append(frame)

    input_frames = np.array(clips)
    input_frames = np.expand_dims(input_frames, axis=0)   # [1,seq,h,w,c]
    input_frames = np.transpose(input_frames, (0, 4, 1, 2, 3))  # [1,3,16,112,112]
    input_frames = torch.tensor(input_frames, dtype=torch.float32).to(device)

    with torch.no_grad():
        outputs = model(input_frames)
        pred_class = outputs.argmax(dim=1).item()
    return CLASSES_LIST[pred_class]
