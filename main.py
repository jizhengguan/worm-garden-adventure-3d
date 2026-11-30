"""Entry point for the 3D Worm's Garden Adventure."""
import sys
import pygame
from game import Game


def main():
    game = Game()
    if len(sys.argv) >= 3 and sys.argv[1] == "--frames":
        count = int(sys.argv[2])
        for _ in range(count):
            game.update(1 / 60)
            game.render()
            game.renderer.present(game.screen)
            game.hud()
            pygame.display.flip()
            game.clock.tick(60)
        pygame.quit()
        return
    game.run()


if __name__ == "__main__":
    main()
