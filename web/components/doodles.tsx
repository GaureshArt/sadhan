function Computer() {
  return (
    <svg className="computer" viewBox="0 0 186 162">
      <path d="M61 122C32 115 9 148 5 127C2 113 27 108 22 122Q18 130 2 126"/>
      <path fill="currentColor" d="M55 27L76 19Q86 16 140 24Q147 25 149 33L151 102Q151 109 145 110L126 117L54 108Z"/>
      <path fill="var(--paper)" d="M43 35Q43 23 55 24Q84 22 122 27Q131 28 131 38L130 107Q130 116 121 117L48 113Q40 113 41 101Z"/>
      <path fill="var(--paper)" d="M53 114L53 121L120 125L141 117L140 113L123 117Z"/>
      <path fill="currentColor" d="M52 43Q52 35 62 36Q92 35 113 39Q120 40 120 48L119 77Q119 85 110 86L60 84Q50 83 51 74Z"/>
      <path stroke="var(--paper)" strokeWidth="5" d="M74 52L74 60M96 53L96 61"/>
      <path stroke="var(--paper)" d="M76 69Q84 79 94 69"/>
      <path stroke="var(--accent)" strokeWidth="5" d="M64 65L68 65M102 66L106 66"/>
      <path d="M92 100Q104 99 116 101M59 98L60 98" strokeWidth="5"/>
      <path stroke="var(--paper)" strokeWidth="2" d="M138 43L138 60M143 42L143 58M135 32L141 30"/>
      <path fill="var(--paper)" d="M43 125L106 129L124 147L123 153L40 149Q35 148 35 144Z"/>
      <path d="M36 143L122 147M48 131L103 134M46 136L108 139M56 130L55 136M69 132L69 137M83 132L84 137M96 133L97 138" strokeWidth="2.3"/>
      <path d="M28 49L11 42M36 34L22 19M50 16L45 4M159 73Q181 78 173 96T150 125Q136 141 153 144"/>
      <path fill="var(--accent)" d="M161 131Q178 131 181 141Q183 149 166 150Q151 150 151 144Q151 137 161 131Z"/>
      <path d="M158 135L163 138" strokeWidth="2.2"/>
    </svg>
  );
}

function Plane() {
  return (
    <svg className="plane" viewBox="0 0 215 175">
      <path strokeWidth="2.5" strokeDasharray="6 9" d="M7 164C72 173 123 104 75 105C31 106 96 193 152 81"/>
      <path fill="var(--paper)" d="M94 44Q155 20 208 8L180 85L152 63L138 78L135 55Z"/>
      <path fill="var(--accent)" d="M135 55L208 8L147 59L138 78Z"/>
      <path d="M148 59L153 64M107 64L93 72M118 75L109 85"/>
    </svg>
  );
}

function Mug() {
  return (
    <svg className="mug" viewBox="0 0 142 140">
      <path d="M40 40C48 32 27 26 42 14M61 37C76 23 50 20 64 4M81 40C91 32 76 24 88 15"/>
      <path fill="var(--paper)" d="M88 72C130 34 148 97 91 109L92 96C128 89 120 64 93 84Z"/>
      <path fill="var(--paper)" d="M18 58Q21 112 42 121Q63 131 85 118Q100 105 101 58Z"/>
      <ellipse cx="59.5" cy="58" rx="41.5" ry="10.5" fill="var(--paper)"/>
      <path fill="currentColor" d="M28 64Q53 54 91 64Q62 72 28 64Z"/>
      <path fill="var(--accent)" strokeWidth="2.5" d="M62 88C47 70 35 91 61 105C91 85 70 74 62 88Z"/>
      <path d="M15 125Q57 130 108 125M41 134Q70 136 92 133"/>
    </svg>
  );
}

export function Doodles() {
  return (
    <div className="doodles" aria-hidden="true">
      <Computer />
      <Plane />
      <Mug />
      <svg className="code" viewBox="0 0 118 74" strokeWidth="6">
        <path d="M34 16Q22 23 6 36L31 56M75 5Q59 35 45 69M91 19L111 41L85 56"/>
      </svg>
      <svg className="spark" viewBox="0 0 70 66">
        <path fill="var(--accent)" d="M23 15Q23 36 44 40Q25 41 23 62Q20 41 3 39Q21 35 23 15Z"/>
        <path d="M53 3Q54 16 66 19Q54 21 52 33Q51 21 40 18Q52 15 53 3Z"/>
      </svg>
      <svg className="twinkle" viewBox="0 0 44 49">
        <path fill="var(--accent)" d="M23 3Q25 22 41 25Q25 27 21 46Q19 28 3 24Q20 20 23 3Z"/>
      </svg>
    </div>
  );
}
