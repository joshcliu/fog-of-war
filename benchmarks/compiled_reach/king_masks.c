#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdlib.h>

static int inside(int x, int y) {
    return x >= 0 && x < 8 && y >= 0 && y < 8;
}

/* From the target square, find enemy attacks after lifting our king. */
static int attacked(const char *board, int x, int y, int white) {
    const char pawn = white ? 'p' : 'P', knight = white ? 'n' : 'N';
    const char king = white ? 'k' : 'K', queen = white ? 'q' : 'Q';
    const char rook = white ? 'r' : 'R', bishop = white ? 'b' : 'B';
    const int pawn_rank = y + (white ? 1 : -1);
    for (int dx = -1; dx <= 1; dx += 2) {
        if (inside(x+dx, pawn_rank) && board[8*pawn_rank+x+dx] == pawn) return 1;
    }
    static const int jumps[][2]={{1,2},{2,1},{2,-1},{1,-2},{-1,-2},{-2,-1},{-2,1},{-1,2}};
    for (size_t i=0; i<8; i++) {
        int a=x+jumps[i][0], b=y+jumps[i][1];
        if (inside(a,b) && board[8*b+a]==knight) return 1;
    }
    for (int dx=-1; dx<=1; dx++) for (int dy=-1; dy<=1; dy++) {
        if (!dx && !dy) continue;
        int a=x+dx, b=y+dy;
        if (inside(a,b) && board[8*b+a]==king) return 1;
        for (; inside(a,b); a+=dx,b+=dy) {
            const char blocker=board[8*b+a];
            if (!blocker) continue;
            if (blocker==queen || blocker==(dx && dy ? bishop : rook)) return 1;
            break;
        }
    }
    return 0;
}

/* Missing own king is encoded in own[], separately from the full 64-bit mask. */
int king_masks(const char **fens, size_t count, int white, uint64_t *masks, uint8_t *own, uint8_t *enemies) {
    for (size_t i=0; i<count; i++) {
        char board[64]={0};
        int x=0, y=7, king=64, enemy=64;
        for (const char *s=fens[i]; *s && *s!=' '; s++) {
            if (*s=='/') { if (x!=8 || !y) return 0; x=0; y--; continue; }
            if (*s>='1' && *s<='8') { x+=*s-'0'; if (x>8) return 0; continue; }
            if (*s=='~') continue;
            if (x>=8 || !strchr("prnbqkPRNBQK",*s)) return 0;
            int sq=8*y+x++;
            board[sq]=*s;
            if (s[1]!='~') {
                if (*s==(white?'K':'k')) king=sq;
                if (*s==(white?'k':'K')) enemy=sq;
            }
        }
        if (x!=8 || y!=0) return 0;
        own[i]=king; enemies[i]=enemy; masks[i]=0;
        if (king==64) continue;
        board[king]=0;
        for (int dx=-1; dx<=1; dx++) for (int dy=-1; dy<=1; dy++) {
            int a=king%8+dx, b=king/8+dy;
            if (!inside(a,b)) continue;
            int sq=8*b+a;
            char piece=board[sq];
            if (piece && (piece<'a')==white) continue;
            if (attacked(board,a,b,white)) masks[i] |= UINT64_C(1)<<sq;
        }
    }
    return 1;
}
