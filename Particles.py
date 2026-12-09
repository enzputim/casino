import pygame
import random
import math
from pygame import gfxdraw

class Particle:
    def __init__(self, x, y, color, size=5, speed=2, angle=None, lifetime=None, gravity=0):
        self.x, self.y = x, y
        self.color = color
        self.size = size
        self.speed = speed * 2
        self.type = "sparkle"
        self.life = lifetime if lifetime is not None else random.uniform(40, 80)
        self.angle = angle if angle is not None else random.uniform(0, math.pi * 2)
        self.vx = math.cos(self.angle) * self.speed
        self.vy = math.sin(self.angle) * self.speed
        self.gravity = gravity
        self.alpha = 255

    def update(self):
        self.x += self.vx
        self.y += self.vy
        self.vy += self.gravity
        self.life -= 1
        self.alpha = max(0, min(255, self.life * 4))

    def draw(self, surface):
        r = max(0, min(255, int(self.color[0])))
        g = max(0, min(255, int(self.color[1])))
        b = max(0, min(255, int(self.color[2])))
        a = max(0, min(255, int(self.alpha)))
        base_color = pygame.Color(r, g, b, a)
        gfxdraw.filled_circle(surface, int(self.x), int(self.y), int(self.size * 1.2), base_color)


class ParticleSystem:
    @staticmethod
    def create_smoke(x, y, count=15, color=(120, 125, 130), speed = (1, 3), life=(50, 80), size=(5, 10)):
        particles = []
        for _ in range(count):
            size_ = random.randint(*size)
            vel = random.uniform(speed[0], speed[-1])
            lifetime = random.uniform(life[0], life[1])
            angle = random.uniform(0, math.pi * 2)
            particles.append(Particle(
                x, y, color, size_, vel, angle, lifetime, gravity=-0.05
            ))
        return particles

    @staticmethod
    def create_explosion(x, y, good=False, count=15):
        colors = [(220, 180, 80), (230, 230, 235)] if good else [(200, 50, 60), (10, 12, 15)]
        particles = []
        for _ in range(count):
            size = random.randint(6, 10) if good else random.randint(4, 8)
            speed = random.uniform(4, 6) if good else random.uniform(3, 5)
            lifetime = random.uniform(40, 80) if good else random.uniform(20, 60)
            angle = random.uniform(0, math.pi * 2)
            particles.append(Particle(
                x, y, colors[0], size, speed, angle, lifetime, gravity=0.1
            ))
        return particles

    @staticmethod
    def create_sparks(x, y, count=8, color=(220, 180, 80), gravity=0.15, life=(30, 60)):
        particles = []
        for _ in range(count):
            size = random.randint(3, 6)
            speed = random.uniform(2, 4)
            lifetime = random.uniform(*life)
            angle = random.uniform(0, math.pi * 2)
            particles.append(Particle(
                x, y, color, size, speed, angle, lifetime, gravity=gravity
            ))
        return particles