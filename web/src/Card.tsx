import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import { suitColor, useDisplay } from "./display";
import { rankLabel, suitSymbol } from "./poker";

const SIZES = {
  sm: "h-11 w-8 text-sm rounded-md",
  md: "h-16 w-11 text-lg rounded-lg",
  lg: "h-20 w-14 text-xl rounded-lg sm:h-24 sm:w-[4.25rem] sm:text-2xl",
  xl: "h-24 w-[4.25rem] text-2xl rounded-xl sm:h-32 sm:w-[5.75rem] sm:text-4xl",
};

interface Props {
  card?: string;
  size?: keyof typeof SIZES;
  /** Rabbit cards and cards that don't play: dimmed. */
  dim?: boolean;
  /** Part of the player's best hand. */
  glow?: boolean;
  delay?: number;
}

/** A playing card that flips face up when dealt. No `card` means face down. */
export function Card({ card, size = "md", dim, glow, delay = 0 }: Props) {
  const box = SIZES[size];
  const { fourColor } = useDisplay();
  if (!card) {
    return (
      <motion.div
        initial={{ y: -20, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        transition={{ delay, type: "spring", stiffness: 400, damping: 30 }}
        className={cn(box, "card-back border-2 border-white/80 shadow-md")}
        aria-label="face-down card"
      />
    );
  }
  return (
    <motion.div
      initial={{ rotateY: 90, y: -12, opacity: 0 }}
      animate={{ rotateY: 0, y: glow ? -4 : 0, opacity: dim ? 0.45 : 1 }}
      transition={{ delay, type: "spring", stiffness: 300, damping: 24 }}
      style={{ transformPerspective: 600 }}
      className={cn(
        box,
        "relative flex select-none flex-col items-center justify-center bg-white font-bold leading-none shadow-md",
        suitColor(card, fourColor),
        glow && "ring-2 ring-gold shadow-[0_0_18px_var(--gold)]",
        dim && "grayscale",
      )}
      aria-label={card}
    >
      <span>{rankLabel(card)}</span>
      <span className="text-[1.15em]">{suitSymbol(card)}</span>
    </motion.div>
  );
}
